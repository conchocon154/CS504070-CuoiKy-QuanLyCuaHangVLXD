import httpx
from fastapi.testclient import TestClient

from gateway.app import app
from tests.conftest import auth_header


def test_api_requires_token_for_reads():
    with TestClient(app) as c:
        assert c.get("/api/catalog/items").status_code == 401


def test_invalid_token_rejected_before_proxying():
    with TestClient(app) as c:
        assert c.get("/api/catalog/items", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_muahang_blocked_from_catalog_writes_at_gateway():
    with TestClient(app) as c:
        r = c.post("/api/catalog/items", json={"code": "X", "name": "x", "unit": "c"}, headers=auth_header("MUA_HANG"))
        assert r.status_code == 403


def test_banhang_blocked_from_reports_at_gateway():
    with TestClient(app) as c:
        assert c.get("/api/reporting/reports/overview", headers=auth_header("BAN_HANG")).status_code == 403


def test_unknown_service_returns_404():
    with TestClient(app) as c:
        assert c.get("/api/khong-co/abc", headers=auth_header("ADMIN")).status_code == 404


def test_login_is_public_and_wrong_path_still_checked():
    with TestClient(app) as c:
        # Đăng nhập không cần token, nhưng tạo người dùng thì cần ADMIN
        r = c.post("/api/auth/users", json={"username": "x", "password": "y", "role": "KE_TOAN"},
                   headers=auth_header("QUAN_LY"))
        assert r.status_code == 403


def test_health_is_public_and_reports_gateway():
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.status_code == 200 and r.json()["gateway"] == "UP"


def test_static_ui_served():
    with TestClient(app) as c:
        r = c.get("/")
        assert r.status_code == 200 and "Quản lý cửa hàng vật liệu xây dựng" in r.text
        assert r.headers["cache-control"] == "no-cache"  # máy khác không chạy giao diện cũ


def test_gateway_echoes_request_id():
    with TestClient(app) as c:
        r = c.get("/api/health", headers={"X-Request-ID": "abc123"})
        assert r.headers["X-Request-ID"] == "abc123"
        assert c.get("/api/health").headers.get("X-Request-ID")  # tự sinh khi client không gửi


def test_gateway_forwards_idempotency_key():
    """Khóa idempotent phải tới được dịch vụ, nếu không thì gửi lại qua gateway sẽ ghi trùng."""
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(req.headers)
        return httpx.Response(201, json={"ok": True})

    with TestClient(app) as c:
        app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        r = c.post("/api/inventory/movements/issue", json={"warehouse_id": 1, "item_id": 1, "qty": 1},
                   headers={**auth_header("THU_KHO"), "Idempotency-Key": "K-GW-1"})
    assert r.status_code == 201
    assert seen.get("idempotency-key") == "K-GW-1"
    assert seen.get("authorization", "").startswith("Bearer ")


def test_service_inventory_lists_layers_without_admin():
    with TestClient(app) as c:
        services = {s["name"]: s for s in c.get("/api/services").json()}
    assert services["catalog"]["layer"] == "entity"
    assert services["purchasing"]["layer"] == "task"
    assert services["auth"]["layer"] == "utility"
    for svc in services.values():
        for op in svc["protected_operations"]:
            assert "ADMIN" not in op["roles"]
    assert services["auth"]["protected_operations"][0]["admin_only"] is True
