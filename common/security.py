"""Xác thực JWT và phân quyền dùng chung cho mọi service (phiên bản 2).

Nguyên tắc:
- Gateway kiểm tra token và quyền theo từng endpoint trước khi chuyển tiếp (lớp ngoài).
- Mỗi service kiểm tra lại bằng cùng một bảng chính sách (lớp trong), phòng khi gọi thẳng cổng service.
- Token là HS256 ký bằng JWT_SECRET dùng chung, nên các service kiểm tra cục bộ, không cần gọi auth-service.
- ADMIN là vai trò tổng: qua được mọi quy tắc, nên KHÔNG liệt kê trong bảng POLICY.
  Bảng POLICY chỉ ghi các vai trò nghiệp vụ.
- Chính sách mặc định là từ chối: thao tác ghi không có quy tắc nào khớp thì chỉ ADMIN được làm.
"""

import os
import re

import jwt
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me-to-a-long-random-string-32b")
ALGORITHM = "HS256"

ROLES = ("ADMIN", "QUAN_LY", "THU_KHO", "MUA_HANG", "BAN_HANG", "KE_TOAN")
SUPER_ROLE = "ADMIN"          # vai trò tổng, có mọi quyền
ADMIN_ONLY: frozenset = frozenset()  # quy tắc không mở cho vai trò nghiệp vụ nào: chỉ ADMIN

# Chính sách theo endpoint: (phương thức, đường dẫn có {tham_số}, vai trò nghiệp vụ được phép).
# Đường dẫn là đường dẫn đầy đủ trên service (auth dùng tiền tố /auth). ADMIN không ghi ở đây.
POLICY: dict[str, list[tuple[str, str, frozenset]]] = {
    "auth": [
        ("POST", "/auth/users", ADMIN_ONLY),
    ],
    "catalog": [
        ("POST", "/items", frozenset({"THU_KHO"})),
        # Lập đơn mua với vật tư mới: catalog trả vật tư cũ nếu trùng, chưa có thì cấp mã tự sinh
        ("POST", "/items/resolve", frozenset({"THU_KHO", "MUA_HANG"})),
        ("PUT", "/items/{id}", frozenset({"THU_KHO"})),
        ("DELETE", "/items/{id}", frozenset({"THU_KHO"})),
    ],
    "inventory": [
        ("POST", "/warehouses", frozenset({"THU_KHO"})),
        ("POST", "/movements/receive", frozenset({"THU_KHO"})),
        ("POST", "/movements/issue", frozenset({"THU_KHO"})),
        ("POST", "/stock/plan", frozenset({"THU_KHO"})),
    ],
    "purchasing": [
        ("POST", "/suppliers", frozenset({"MUA_HANG"})),
        ("POST", "/orders", frozenset({"MUA_HANG"})),
        ("POST", "/orders/{id}/confirm", frozenset({"MUA_HANG"})),
        ("POST", "/orders/{id}/approve", frozenset({"QUAN_LY"})),
        ("POST", "/orders/{id}/reject", frozenset({"QUAN_LY"})),
        ("POST", "/orders/{id}/receive", frozenset({"THU_KHO"})),
        ("POST", "/orders/{id}/cancel", frozenset({"MUA_HANG"})),
    ],
    "sales": [
        ("POST", "/customers", frozenset({"BAN_HANG"})),
        ("POST", "/orders", frozenset({"BAN_HANG"})),
        ("POST", "/orders/{id}/submit", frozenset({"BAN_HANG"})),
        ("POST", "/orders/{id}/ship", frozenset({"THU_KHO"})),
        ("POST", "/orders/{id}/deliver", frozenset({"THU_KHO", "BAN_HANG"})),
        ("POST", "/orders/{id}/shipment", frozenset({"THU_KHO"})),
        ("POST", "/orders/{id}/cancel", frozenset({"BAN_HANG"})),
        # Soạn hàng có quét: thủ kho lập phiếu soạn, quét từng vị trí lấy hàng
        ("POST", "/orders/{id}/pick", frozenset({"THU_KHO"})),
        ("POST", "/orders/{id}/pick/scan", frozenset({"THU_KHO"})),
        ("POST", "/orders/{id}/pick/reset", frozenset({"THU_KHO"})),
        # Mã nhận hàng: chỉ bán hàng xem để báo khách; thủ kho, tài xế không xem được
        ("GET", "/orders/{id}/delivery-code", frozenset({"BAN_HANG"})),
        ("POST", "/orders/{id}/delivery-code/unlock", frozenset({"BAN_HANG"})),
        ("POST", "/orders/{id}/delivery-code/check", frozenset()),  # chỉ dịch vụ vận chuyển (token dịch vụ)
        # Hoàn kho khi giao không thành công
        ("POST", "/orders/{id}/return", frozenset({"THU_KHO"})),
        # Hàng đã xuất (không giá) cho vận chuyển in phiếu giao cho xe
        ("GET", "/orders/{id}/delivery-summary", frozenset({"THU_KHO", "BAN_HANG"})),
    ],
    "shipping": [
        ("POST", "/vehicles", frozenset({"THU_KHO"})),
        ("POST", "/shipments", frozenset({"THU_KHO"})),
        ("POST", "/shipments/{id}/status", frozenset({"THU_KHO", "BAN_HANG"})),
        # Mô phỏng phía hãng vận chuyển cập nhật hành trình (chỉ dùng để demo)
        ("POST", "/shipments/{id}/simulate", frozenset({"THU_KHO"})),
        ("POST", "/shipments/{id}/sync", frozenset({"THU_KHO", "BAN_HANG"})),
        # Quét nhãn kiện khi xếp lên xe / bàn giao hãng
        ("POST", "/shipments/{id}/scan", frozenset({"THU_KHO"})),
        # Phiếu giao cho xe, bảng kê chuyến xe: có SĐT, địa chỉ đầy đủ của người nhận nên chỉ kho và bán hàng in
        ("GET", "/shipments/{id}/trip-sheet/print", frozenset({"THU_KHO", "BAN_HANG"})),
        ("GET", "/vehicles/{id}/trip-sheet/print", frozenset({"THU_KHO", "BAN_HANG"})),
    ],
    "reporting": [
        # Báo cáo là dữ liệu nhạy cảm: không mở cho mọi nhân viên
        ("GET", "/reports/{name}", frozenset({"QUAN_LY", "KE_TOAN"})),
    ],
}

# Luôn mở, không cần token
PUBLIC_PATHS = ("/health", "/metrics", "/docs", "/openapi.json", "/redoc")


class AuthError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _pattern_to_regex(pattern: str) -> re.Pattern:
    parts = re.split(r"\{[^}]+\}", pattern)
    regex = "[^/]+".join(re.escape(p) for p in parts)
    return re.compile(f"^{regex}$")


_COMPILED = {
    svc: [(method, _pattern_to_regex(path), roles, path) for method, path, roles in rules]
    for svc, rules in POLICY.items()
}


# Endpoint công khai hoàn toàn (không cần token)
PUBLIC_ROUTES = {("POST", "/auth/login")}
# Tra cứu vận đơn cho khách (shipping): chỉ đọc, dữ liệu cá nhân đã che bớt
PUBLIC_PATTERNS = [("GET", re.compile(r"^/track/[A-Za-z0-9-]{4,40}$"))]


def is_public(method: str, path: str) -> bool:
    return (method, path) in PUBLIC_ROUTES or any(m == method and rx.match(path) for m, rx in PUBLIC_PATTERNS)


def service_token(service: str, minutes: int = 2) -> str:
    """Token ngắn hạn cho lời gọi giữa dịch vụ không có người dùng đứng sau (ví dụ shipping báo sales đã giao).
    Ký bằng cùng JWT_SECRET, vai trò ADMIN, tên dạng svc-<dịch vụ> để nhật ký thấy rõ ai gọi."""
    from datetime import datetime, timedelta, timezone
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({"sub": f"svc-{service}", "role": "ADMIN", "exp": exp}, JWT_SECRET, algorithm=ALGORITHM)


def required_roles(service: str, method: str, path: str) -> frozenset | None:
    """Vai trò nghiệp vụ được phép cho một endpoint (ADMIN luôn được, không nằm trong kết quả).
    None nghĩa là chỉ cần đăng nhập (GET thường)."""
    for rule_method, regex, roles, _ in _COMPILED.get(service, []):
        if rule_method == method and regex.match(path):
            return roles
    if method == "GET":
        return None
    return ADMIN_ONLY  # mặc định từ chối: thao tác ghi lạ chỉ ADMIN làm được


def authorize(authorization: str | None, allowed_roles: frozenset | set | None = None) -> dict:
    """Trả về claims nếu token hợp lệ và đúng vai trò (ADMIN luôn đúng). Ném AuthError (401/403) nếu không."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthError(401, "Chưa đăng nhập")
    try:
        claims = jwt.decode(authorization[7:], JWT_SECRET, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise AuthError(401, "Token không hợp lệ hoặc đã hết hạn")
    role = claims.get("role")
    if allowed_roles is not None and role != SUPER_ROLE and role not in allowed_roles:
        raise AuthError(403, f"Vai trò '{role}' không có quyền thực hiện thao tác này")
    return claims


def install_guard(app: FastAPI, service: str, public_paths: tuple[str, ...] = ()) -> None:
    """Gắn middleware: GET của service không cần token (gateway đã kiểm tra); thao tác ghi cần đúng vai trò."""

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if is_public(request.method, path) or path.startswith(PUBLIC_PATHS + tuple(public_paths)):
            return await call_next(request)
        roles = required_roles(service, request.method, path)
        # GET không có quy tắc riêng: service mở cho gọi nội bộ, gateway đã kiểm tra đăng nhập
        if roles is None and request.method == "GET":
            return await call_next(request)
        try:
            authorize(request.headers.get("authorization"), roles)
        except AuthError as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status)
        return await call_next(request)
