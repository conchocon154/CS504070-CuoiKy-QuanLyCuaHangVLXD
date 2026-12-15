from fastapi.testclient import TestClient

from catalog_service.main import app
from tests.conftest import auth_header


def _item(code="XM-1", **extra):
    body = {"code": code, "name": "Xi măng", "unit": "bao", "category": "Xi măng", "min_stock": 10, "unit_price": 91000}
    body.update(extra)
    return body


def test_create_and_get_item():
    with TestClient(app, headers=auth_header("ADMIN")) as c:
        r = c.post("/items", json=_item("t-create-1"))
        assert r.status_code == 201
        item = r.json()
        assert item["code"] == "T-CREATE-1"  # mã được chuẩn hóa thành chữ hoa
        assert item["active"] is True
        assert c.get(f"/items/{item['id']}").json()["name"] == "Xi măng"


def test_duplicate_code_rejected():
    with TestClient(app, headers=auth_header("ADMIN")) as c:
        c.post("/items", json=_item("t-dup"))
        assert c.post("/items", json=_item("t-dup")).status_code == 409


def test_negative_min_stock_rejected():
    with TestClient(app, headers=auth_header("ADMIN")) as c:
        assert c.post("/items", json=_item("t-neg", min_stock=-1)).status_code == 422


def test_soft_delete_hides_item_from_default_list():
    with TestClient(app, headers=auth_header("ADMIN")) as c:
        item = c.post("/items", json=_item("t-del")).json()
        assert c.delete(f"/items/{item['id']}").status_code == 204
        codes = [i["code"] for i in c.get("/items").json()]
        assert "T-DEL" not in codes
        assert c.get(f"/items/{item['id']}").json()["active"] is False


def test_missing_item_returns_404():
    with TestClient(app, headers=auth_header("ADMIN")) as c:
        assert c.get("/items/999999").status_code == 404


def test_write_requires_token():
    with TestClient(app) as c:
        assert c.post("/items", json=_item("t-anon")).status_code == 401


def test_muahang_cannot_write_catalog():
    with TestClient(app, headers=auth_header("MUA_HANG")) as c:
        assert c.post("/items", json=_item("t-role")).status_code == 403


def test_read_allowed_without_token_at_service_level():
    # Gateway mới là nơi bắt buộc đăng nhập cho GET; service chỉ bảo vệ thao tác ghi
    with TestClient(app) as c:
        assert c.get("/items").status_code == 200


def test_expired_token_rejected():
    from tests.conftest import make_token

    with TestClient(app) as c:
        r = c.post("/items", json=_item("t-exp"), headers={"Authorization": f"Bearer {make_token('ADMIN', expired=True)}"})
        assert r.status_code == 401


def test_metrics_endpoint_exposed():
    with TestClient(app) as c:
        c.get("/items")
        body = c.get("/metrics").text
        assert "http_requests_total" in body
