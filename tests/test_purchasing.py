import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import purchasing_service.main as pur
from purchasing_service.main import app
from tests.conftest import auth_header


@pytest.fixture
def client(monkeypatch):
    # Giả lập catalog và inventory: vật tư 1..5 hợp lệ, đơn giá 1.000; vật tư 999 không tồn tại
    def fake_check_item(item_id: int) -> dict:
        if item_id == 999:
            raise HTTPException(404, "Vật tư 999 không tồn tại")
        return {"id": item_id, "code": f"ITEM-{item_id}", "active": True, "unit_price": 1000.0}

    monkeypatch.setattr(pur, "_check_item", fake_check_item)
    monkeypatch.setattr(pur, "_check_warehouse", lambda wh_id: None)
    with TestClient(app, headers=auth_header("MUA_HANG", "muahang")) as c:
        yield c


def _supplier(c, code):
    return c.post("/suppliers", json={"code": code, "name": "NCC test"}).json()


def _order(c, supplier_id, lines):
    return c.post("/orders", json={"supplier_id": supplier_id, "warehouse_id": 1, "lines": lines}).json()


def test_small_order_goes_straight_to_ordered(client):
    sup = _supplier(client, "T-NCC-1")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 5}])
    assert order["status"] == "DRAFT" and order["created_by"] == "muahang"
    confirmed = client.post(f"/orders/{order['id']}/confirm").json()
    assert confirmed["status"] == "ORDERED"


def test_large_order_waits_for_quanly_approval(client):
    sup = _supplier(client, "T-NCC-2")
    # 20.000 x 1.000 = 20.000.000 > hạn mức 10.000.000
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 20000}])
    pending = client.post(f"/orders/{order['id']}/confirm").json()
    assert pending["status"] == "PENDING_APPROVAL"

    # MUA_HANG không được tự duyệt đơn của chính mình
    assert client.post(f"/orders/{order['id']}/approve").status_code == 403

    with TestClient(app, headers=auth_header("QUAN_LY", "quanly")) as manager:
        approved = manager.post(f"/orders/{order['id']}/approve").json()
        assert approved["status"] == "ORDERED"
        assert approved["approved_by"] == "quanly"
        events = manager.get(f"/orders/{order['id']}/events").json()
        assert [e["event"] for e in events] == ["CREATED", "PENDING_APPROVAL", "ORDERED"]


def test_rejected_order_is_terminal(client):
    sup = _supplier(client, "T-NCC-3")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 20000}])
    client.post(f"/orders/{order['id']}/confirm")
    with TestClient(app, headers=auth_header("QUAN_LY", "quanly")) as manager:
        rejected = manager.post(f"/orders/{order['id']}/reject", json={"reason": "Ngoài ngân sách"}).json()
        assert rejected["status"] == "REJECTED"
        assert manager.post(f"/orders/{order['id']}/approve").status_code == 409


def test_receive_only_by_thukho_and_admin(client, monkeypatch):
    sup = _supplier(client, "T-NCC-4")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 4}])
    client.post(f"/orders/{order['id']}/confirm")
    line_id = order["lines"][0]["id"]
    body = {"lines": [{"line_id": line_id, "qty": 1}]}
    monkeypatch.setattr(pur, "_post_receipt", lambda *a, **k: None)
    # MUA_HANG bị từ chối ở lớp service (middleware), dù gateway đã cho qua
    assert client.post(f"/orders/{order['id']}/receive", json=body).status_code == 403
    with TestClient(app, headers=auth_header("THU_KHO", "thukho")) as wh:
        assert wh.post(f"/orders/{order['id']}/receive", json=body).status_code == 200


def test_partial_receive_then_full(client, monkeypatch):
    sup = _supplier(client, "T-NCC-5")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 10}])
    client.post(f"/orders/{order['id']}/confirm")
    monkeypatch.setattr(pur, "_post_receipt", lambda *a, **k: None)
    line_id = order["lines"][0]["id"]
    with TestClient(app, headers=auth_header("THU_KHO", "thukho")) as wh:
        partial = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": line_id, "qty": 4}]}).json()
        assert partial["status"] == "ORDERED" and partial["lines"][0]["qty_received"] == 4
        over = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": line_id, "qty": 7}]})
        assert over.status_code == 422
        done = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": line_id, "qty": 6}]}).json()
        assert done["status"] == "RECEIVED" and done["received_at"]


def test_inventory_failure_keeps_received_lines_consistent(client, monkeypatch):
    sup = _supplier(client, "T-NCC-6")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 2}, {"item_id": 2, "qty": 2}])
    client.post(f"/orders/{order['id']}/confirm")
    l1, l2 = order["lines"]
    calls = {"n": 0}

    def flaky_receipt(wh, item, qty, reference, token, idem_key=None, details=None):
        calls["n"] += 1
        if calls["n"] == 2:
            raise HTTPException(503, "Nhập kho thất bại: kho không khả dụng")

    monkeypatch.setattr(pur, "_post_receipt", flaky_receipt)
    with TestClient(app, headers=auth_header("THU_KHO", "thukho")) as wh:
        r = wh.post(f"/orders/{order['id']}/receive", json={"lines": [
            {"line_id": l1["id"], "qty": 2}, {"line_id": l2["id"], "qty": 2},
        ]})
        assert r.status_code == 503
        after = wh.get(f"/orders/{order['id']}").json()
    by_id = {l["id"]: l for l in after["lines"]}
    assert by_id[l1["id"]]["qty_received"] == 2   # dòng 1 đã vào kho nên được ghi nhận
    assert by_id[l2["id"]]["qty_received"] == 0   # dòng 2 thất bại
    assert after["status"] == "ORDERED"


def test_cancel_blocked_after_partial_receipt(client, monkeypatch):
    sup = _supplier(client, "T-NCC-7")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 2}])
    client.post(f"/orders/{order['id']}/confirm")
    monkeypatch.setattr(pur, "_post_receipt", lambda *a, **k: None)
    with TestClient(app, headers=auth_header("THU_KHO", "thukho")) as wh:
        wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": order["lines"][0]["id"], "qty": 1}]})
    assert client.post(f"/orders/{order['id']}/cancel").status_code == 409


def test_unknown_item_rejects_whole_order(client):
    sup = _supplier(client, "T-NCC-8")
    r = client.post("/orders", json={"supplier_id": sup["id"], "warehouse_id": 1, "lines": [
        {"item_id": 1, "qty": 1}, {"item_id": 999, "qty": 1},
    ]})
    assert r.status_code == 404
    assert all(o["supplier_id"] != sup["id"] for o in client.get("/orders").json())


def test_thukho_cannot_create_supplier_or_order(client):
    with TestClient(app, headers=auth_header("THU_KHO", "thukho")) as wh:
        assert wh.post("/suppliers", json={"code": "T-NCC-9", "name": "x"}).status_code == 403
    with TestClient(app) as anon:
        assert anon.post("/suppliers", json={"code": "T-NCC-10", "name": "x"}).status_code == 401


def test_timeout_leaves_pending_receipt_and_retry_does_not_double_receive(client, monkeypatch):
    """Kho đã ghi nhưng phản hồi bị mất: phiếu giữ PENDING; lần nhận sau gửi lại đúng khóa, kho không nhập lần hai."""
    sup = _supplier(client, "T-NCC-11")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 10}])
    client.post(f"/orders/{order['id']}/confirm")
    line_id = order["lines"][0]["id"]

    applied: dict[str, float] = {}     # kho giả lập có idempotency: khóa -> số lượng
    state = {"lose_response": True}

    def inventory(wh, item, qty, reference, token, idem_key=None, details=None):
        if idem_key not in applied:
            applied[idem_key] = qty      # kho ghi nhận
        if state["lose_response"]:
            state["lose_response"] = False
            raise HTTPException(503, "Dịch vụ kho không phản hồi, phiếu nhập đang chờ đối soát")

    monkeypatch.setattr(pur, "_post_receipt", inventory)
    with TestClient(app, headers=auth_header("THU_KHO", "thukho")) as wh:
        first = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": line_id, "qty": 4}]})
        assert first.status_code == 503
        receipts = wh.get(f"/orders/{order['id']}/receipts").json()
        assert [r["status"] for r in receipts] == ["PENDING"]
        assert wh.post(f"/orders/{order['id']}/cancel", headers=auth_header("MUA_HANG")).status_code == 409

        # Lần sau: đối soát phiếu treo trước (cùng khóa), rồi nhận tiếp 6 cái còn lại
        done = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": line_id, "qty": 6}]}).json()
        assert done["status"] == "RECEIVED"
        assert done["lines"][0]["qty_received"] == 10
    assert sum(applied.values()) == 10    # kho chỉ nhận đúng 10, không nhận trùng 4
    assert len(applied) == 2


def test_rejected_receipt_is_marked_failed_not_pending(client, monkeypatch):
    sup = _supplier(client, "T-NCC-12")
    order = _order(client, sup["id"], [{"item_id": 1, "qty": 3}])
    client.post(f"/orders/{order['id']}/confirm")

    def reject(*a, **k):
        raise HTTPException(422, "Nhập kho thất bại: vật tư đã ngừng sử dụng")

    monkeypatch.setattr(pur, "_post_receipt", reject)
    with TestClient(app, headers=auth_header("THU_KHO")) as wh:
        r = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": order["lines"][0]["id"], "qty": 3}]})
        assert r.status_code == 422
        assert [x["status"] for x in wh.get(f"/orders/{order['id']}/receipts").json()] == ["FAILED"]
