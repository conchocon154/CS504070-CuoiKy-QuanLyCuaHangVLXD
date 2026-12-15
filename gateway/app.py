"""API Gateway: một cửa vào duy nhất cho giao diện và client (phiên bản 2). Cổng 9100.

- /api/auth/*            -> auth-service (đăng nhập không cần token)
- /api/<service>/<path>  -> chuyển tiếp sau khi kiểm tra JWT và vai trò theo endpoint
- /api/health            -> trạng thái tất cả service
- /api/docs              -> mục lục API (liên kết tới OpenAPI của từng service)
- /api/services          -> danh bạ dịch vụ: lớp, năng lực, phụ thuộc, quyền ghi, trạng thái, phiên bản
- /metrics               -> metrics Prometheus của gateway
- /                      -> giao diện web tĩnh
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator

from common.observability import install_request_id, trace_headers
from common.registry import SERVICE_INVENTORY
from common.security import POLICY, AuthError, authorize, is_public, required_roles

ROOT = Path(__file__).resolve().parents[1]

SERVICES = {
    "auth": os.getenv("AUTH_URL", "http://127.0.0.1:9104"),
    "catalog": os.getenv("CATALOG_URL", "http://127.0.0.1:9101"),
    "inventory": os.getenv("INVENTORY_URL", "http://127.0.0.1:9102"),
    "purchasing": os.getenv("PURCHASING_URL", "http://127.0.0.1:9103"),
    "sales": os.getenv("SALES_URL", "http://127.0.0.1:9105"),
    "reporting": os.getenv("REPORTING_URL", "http://127.0.0.1:9106"),
    "shipping": os.getenv("SHIPPING_URL", "http://127.0.0.1:9107"),
}

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Một connection pool cho mỗi vòng đời ứng dụng (gắn với event loop đang chạy)
    app.state.http = httpx.AsyncClient(timeout=10.0)
    yield
    await app.state.http.aclose()


app = FastAPI(title="API Gateway", version="2.3.0", lifespan=lifespan)
install_request_id(app, "gateway")
Instrumentator().instrument(app).expose(app)


@app.get("/api/health")
async def health(request: Request):
    client = request.app.state.http
    result = {"gateway": "UP"}
    for name, base in SERVICES.items():
        try:
            resp = await client.get(f"{base}/health", timeout=2.0)
            result[name] = "UP" if resp.status_code == 200 else "DOWN"
        except httpx.HTTPError:
            result[name] = "DOWN"
    return result


@app.get("/api/docs")
async def api_index():
    """Mục lục API: đường dẫn gateway và tài liệu OpenAPI của từng service."""
    return {
        name: {
            "gateway_prefix": f"/api/{name}",
            "openapi_via_gateway": None if name == "auth" else f"/api/{name}/openapi.json",
            "service_docs": f"{base}/docs",
        }
        for name, base in SERVICES.items()
    }


@app.get("/api/services")
async def service_inventory(request: Request):
    """Danh bạ dịch vụ: dữ liệu tĩnh từ common/registry.py cộng trạng thái và phiên bản đọc trực tiếp."""
    client = request.app.state.http
    result = []
    for name, meta in SERVICE_INVENTORY.items():
        base = SERVICES[name]
        status, version = "DOWN", None
        try:
            health = await client.get(f"{base}/health", timeout=2.0)
            status = "UP" if health.status_code == 200 else "DOWN"
            spec = await client.get(f"{base}/openapi.json", timeout=2.0)
            version = spec.json().get("info", {}).get("version")
        except (httpx.HTTPError, ValueError):
            pass
        writes = [
            # ADMIN là vai trò tổng, luôn được phép, nên không liệt kê ở đây
            {"method": m, "path": p, "roles": sorted(r), "admin_only": not r}
            for m, p, r in POLICY.get(name, [])
        ]
        result.append({"name": name, "gateway_prefix": f"/api/{name}", "status": status, "version": version,
                       **meta, "protected_operations": writes})
    return result


@app.api_route("/api/{service}/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy(service: str, path: str, request: Request):
    base = SERVICES.get(service)
    if base is None:
        return JSONResponse({"detail": f"Không có service '{service}'"}, status_code=404)

    # Đường dẫn trên service: auth dùng tiền tố /auth, các service khác dùng gốc
    prefix = "/auth" if service == "auth" else ""
    full_path = f"{prefix}/{path}"
    method = request.method

    if not is_public(method, full_path):
        roles = required_roles(service, method, full_path)
        try:
            # GET không có quy tắc riêng chỉ cần đăng nhập; thao tác ghi cần đúng vai trò
            authorize(request.headers.get("authorization"), roles)
        except AuthError as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status)

    body = await request.body()
    headers = trace_headers({"content-type": request.headers.get("content-type", "application/json")})
    # Chuyển tiếp các header mà dịch vụ phía sau cần: token và khóa chống ghi trùng khi gửi lại
    for name in ("authorization", "idempotency-key"):
        if name in request.headers:
            headers[name] = request.headers[name]
    try:
        resp = await request.app.state.http.request(
            method,
            f"{base}{full_path}",
            params=request.query_params,
            content=body,
            headers=headers,
        )
    except httpx.HTTPError:
        return JSONResponse({"detail": f"Dịch vụ '{service}' không khả dụng"}, status_code=503)

    return Response(
        content=resp.content,
        status_code=resp.status_code,
        media_type=resp.headers.get("content-type"),
    )


@app.middleware("http")
async def no_stale_ui(request: Request, call_next):
    """Trang giao diện luôn được trình duyệt hỏi lại bản mới (vẫn dùng ETag), để máy khác không chạy giao diện cũ."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=ROOT / "gateway" / "static", html=True), name="static")
