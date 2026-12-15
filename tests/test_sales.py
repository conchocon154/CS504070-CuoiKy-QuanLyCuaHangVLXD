"""Đơn bán và giao hàng theo kiểu Saga, chạy với catalog + inventory + sales trong cùng tiến trình."""

import pytest
from fastapi.testclient import TestClient

import catalog_service.main as cat
import inventory_service.main as inv
import sales_service.main as sal
from tests.conftest import auth_header

CATALOG = "http://127.0.0.1:9101"
INVENTORY = "http://127.0.0.1:9102"
SALES = "http://127.0.0.1:9105"


@pytest.fixture
def world(routed_http):
    with TestClient(cat.app, headers=auth_header("ADMIN")) as c_cat, \
         TestClient(inv.app) as c_inv, TestClient(sal.app) as c_sal:
        routed_http({CATALOG: c_cat, INVENTORY: c_inv, SALES: c_sal})
        # Vật tư: 1 có giá nhập 1.000, vật tư 2 có giá nhập 2.000
        c_cat.post("/items", json={"code": "V1", "name": "Vật tư 1", "unit": "cái", "unit_price": 1000})
        c_cat.post("/items", json={"code": "V2", "name": "Vật tư 2", "unit": "cái", "unit_price": 2000})
        c_inv.post("/warehouses", json={"code": "KHO-T", "name": "Kho test"},
                   headers=auth_header("THU_KHO"))
        wh = [w for w in c_inv.get("/warehouses").json() if w["code"] == "KHO-T"][0]
        for item_id, qty in ((1, 10), (2, 5)):
            c_inv.post("/movements/receive", json={"warehouse_id": wh["id"], "item_id": item_id, "qty": qty},
                       headers=auth_header("THU_KHO"))
        cust = c_sal.post("/customers", json={"code": "KH-T", "name": "Khách test"},
                          headers=auth_header("BAN_HANG")).json()
        yield {"cat": c_cat, "inv": c_inv, "sal": c_sal, "wh": wh["id"], "customer": cust["id"]}


def _stock(world, item_id):
    rows = world["inv"].get("/stock", params={"warehouse_id": world["wh"], "item_id": item_id}).json()
    return sum(r["qty"] for r in rows)


def _order(world, lines):
    return world["sal"].post("/orders", json={"customer_id": world["customer"], "warehouse_id": world["wh"], "lines": lines},
                             headers=auth_header("BAN_HANG", "banhang")).json()


def test_price_defaults_to_cost_plus_markup_and_snapshots_cost(world):
    order = _order(world, [{"item_id": 1, "qty": 2}])
    line = order["lines"][0]
    assert line["cost_price"] == 1000
    assert line["unit_price"] == 1200  # mặc định +20%


def test_ship_success_reduces_stock_and_marks_shipped(world):
    order = _order(world, [{"item_id": 1, "qty": 4}, {"item_id": 2, "qty": 2}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    shipped = world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO", "thukho")).json()
    assert shipped["status"] == "SHIPPED" and shipped["shipped_by"] == "thukho"
    assert _stock(world, 1) == 6 and _stock(world, 2) == 3
    # lợi nhuận gộp = doanh thu - giá vốn: 4×(1200-1000) + 2×(2400-2000) = 800 + 800
    assert shipped["gross_profit"] == 1600


def test_ship_is_all_or_nothing_with_compensation(world):
    # Dòng 1 đủ hàng, dòng 2 đòi 50 nhưng kho chỉ có 5: dòng 1 phải được hoàn lại
    order = _order(world, [{"item_id": 1, "qty": 4}, {"item_id": 2, "qty": 50}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    r = world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO", "thukho"))
    assert r.status_code == 409
    assert "đã hoàn tác 1 lệnh xuất" in r.json()["detail"]
    assert _stock(world, 1) == 10  # đã được bù trừ đầy đủ
    after = world["sal"].get(f"/orders/{order['id']}").json()
    assert after["status"] == "SUBMITTED" and after["needs_reconciliation"] == 0
    events = [e["event"] for e in world["sal"].get(f"/orders/{order['id']}/events").json()]
    assert "SHIP_ROLLED_BACK" in events


def test_compensation_failure_flags_order_for_reconciliation(world, monkeypatch):
    order = _order(world, [{"item_id": 1, "qty": 4}, {"item_id": 2, "qty": 50}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    real_move = sal._inventory_move

    def broken_receive(path, payload, token, idem_key):
        if path == "/movements/receive":
            return "rejected", "kho tạm thời từ chối"
        return real_move(path, payload, token, idem_key)

    monkeypatch.setattr(sal, "_inventory_move", broken_receive)
    r = world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO", "thukho"))
    assert r.status_code == 500
    after = world["sal"].get(f"/orders/{order['id']}").json()
    assert after["needs_reconciliation"] == 1
    assert _stock(world, 1) == 6  # bù trừ thất bại nên tồn thực tế vẫn bị trừ


def test_only_thukho_can_ship(world):
    order = _order(world, [{"item_id": 1, "qty": 1}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    assert world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("BAN_HANG")).status_code == 403


def test_cancel_allowed_before_ship_only(world):
    order = _order(world, [{"item_id": 1, "qty": 1}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO", "thukho"))
    assert world["sal"].post(f"/orders/{order['id']}/cancel", headers=auth_header("BAN_HANG")).status_code == 409


def test_submit_warns_when_stock_short_but_does_not_block(world):
    order = _order(world, [{"item_id": 2, "qty": 50}])
    r = world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG")).json()
    assert r["status"] == "SUBMITTED"
    assert r["stock_warnings"] == [{"item_id": 2, "on_hand": 5, "qty_ordered": 50}]


def test_lost_response_on_issue_is_resolved_by_key_lookup(world, monkeypatch):
    """Kho đã xuất nhưng phản hồi bị mất: sales tra cứu theo khóa, coi là thành công, không xuất lại."""
    order = _order(world, [{"item_id": 1, "qty": 4}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    real_move = sal._inventory_move

    def lose_first_response(path, payload, token, idem_key):
        result = real_move(path, payload, token, idem_key)   # kho thật sự ghi
        return ("unknown", "timeout") if path == "/movements/issue" else result

    monkeypatch.setattr(sal, "_inventory_move", lose_first_response)
    shipped = world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO"))
    assert shipped.status_code == 200 and shipped.json()["status"] == "SHIPPED"
    assert _stock(world, 1) == 6  # trừ đúng một lần


def test_inventory_replays_same_idempotency_key(world):
    body = {"warehouse_id": world["wh"], "item_id": 1, "qty": 3}
    h = {**auth_header("THU_KHO"), "Idempotency-Key": "test-key-1"}
    first = world["inv"].post("/movements/issue", json=body, headers=h).json()
    again = world["inv"].post("/movements/issue", json=body, headers=h).json()
    assert first["replayed"] is False and again["replayed"] is True
    assert again["id"] == first["id"]
    assert _stock(world, 1) == 7  # chỉ trừ một lần
    # Cùng khóa nhưng nội dung khác: từ chối
    other = world["inv"].post("/movements/issue", json={**body, "qty": 5}, headers=h)
    assert other.status_code == 409
    assert world["inv"].get("/movements/by-key/test-key-1").json()["qty"] == 3


def test_request_id_flows_into_audit_events(world):
    order = _order(world, [{"item_id": 1, "qty": 1}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers={**auth_header("BAN_HANG"), "X-Request-ID": "trace-abc"})
    events = world["sal"].get(f"/orders/{order['id']}/events").json()
    assert events[-1]["event"] == "SUBMITTED" and events[-1]["request_id"] == "trace-abc"
