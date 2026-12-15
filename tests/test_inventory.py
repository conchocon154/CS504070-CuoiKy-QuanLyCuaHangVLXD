import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import inventory_service.main as inv
from inventory_service.main import app
from tests.conftest import auth_header


@pytest.fixture
def client(monkeypatch):
    # Giả lập catalog-service: vật tư id 1..5 đều hợp lệ, id 999 không tồn tại
    def fake_fetch_item(item_id: int) -> dict:
        if item_id == 999:
            raise HTTPException(404, "Vật tư 999 không tồn tại")
        return {"id": item_id, "code": f"ITEM-{item_id}", "active": True, "min_stock": 0}

    monkeypatch.setattr(inv, "fetch_item", fake_fetch_item)
    with TestClient(app, headers=auth_header("THU_KHO")) as c:
        yield c


def _warehouse(c, code):
    return c.post("/warehouses", json={"code": code, "name": "Kho test"}).json()


def test_receive_then_issue_updates_stock(client):
    wh = _warehouse(client, "T-KHO-A")
    r = client.post("/movements/receive", json={"warehouse_id": wh["id"], "item_id": 1, "qty": 10})
    assert r.status_code == 201
    assert r.json()["new_qty"] == 10

    r = client.post("/movements/issue", json={"warehouse_id": wh["id"], "item_id": 1, "qty": 4})
    assert r.json()["new_qty"] == 6

    stock = client.get("/stock", params={"warehouse_id": wh["id"], "item_id": 1}).json()
    assert stock[0]["qty"] == 6


def test_issue_more_than_stock_is_rejected(client):
    wh = _warehouse(client, "T-KHO-B")
    client.post("/movements/receive", json={"warehouse_id": wh["id"], "item_id": 2, "qty": 3})
    r = client.post("/movements/issue", json={"warehouse_id": wh["id"], "item_id": 2, "qty": 5})
    assert r.status_code == 409
    assert "Không đủ tồn kho" in r.json()["detail"]


def test_unknown_item_is_rejected(client):
    wh = _warehouse(client, "T-KHO-C")
    r = client.post("/movements/receive", json={"warehouse_id": wh["id"], "item_id": 999, "qty": 1})
    assert r.status_code == 404


def test_unknown_warehouse_is_rejected(client):
    r = client.post("/movements/receive", json={"warehouse_id": 987654, "item_id": 1, "qty": 1})
    assert r.status_code == 404


def test_movement_must_have_positive_qty(client):
    wh = _warehouse(client, "T-KHO-D")
    r = client.post("/movements/receive", json={"warehouse_id": wh["id"], "item_id": 1, "qty": 0})
    assert r.status_code == 422


def test_muahang_cannot_receive_stock():
    # MUA_HANG tạo đơn nhưng không được tự nhập kho
    with TestClient(app, headers=auth_header("MUA_HANG")) as c:
        r = c.post("/movements/receive", json={"warehouse_id": 1, "item_id": 1, "qty": 1})
        assert r.status_code == 403
