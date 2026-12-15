"""Chống giao nhầm: soạn hàng có quét, nhãn kiện QR quét lên xe, mã nhận hàng 6 số, hoàn kho đúng lô khi giao hỏng."""

from datetime import date, timedelta

import pytest

import sales_service.main as sal_mod
from tests.conftest import auth_header
from tests.test_sales import _order, _stock, world  # noqa: F401
from tests.test_shipping import _code, _load_all, ship_world  # noqa: F401

SOON = (date.today() + timedelta(days=20)).isoformat()
LATER = (date.today() + timedelta(days=200)).isoformat()
KHO = auth_header("THU_KHO", "thukho")


@pytest.fixture
def picking(world, monkeypatch):
    """Bật bắt buộc soạn hàng; vật tư 1 thêm hai lô ở hai kệ: L-A hạn gần (3 cái), L-B hạn xa (4 cái)."""
    monkeypatch.setattr(sal_mod, "REQUIRE_PICKING", True)
    for lot, bin_, exp, q in (("L-A", "A-01", SOON, 3), ("L-B", "B-02", LATER, 4)):
        r = world["inv"].post("/movements/receive", json={"warehouse_id": world["wh"], "item_id": 1, "qty": q, "lot_no": lot,
                                                          "bin": bin_, "expiry_date": exp}, headers=KHO)
        assert r.status_code == 201, r.text
    return world


def _submitted(w, lines):
    order = _order(w, lines)
    w["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    return order


def _scan(w, order, code, lot="", qty=1):
    return w["sal"].post(f"/orders/{order['id']}/pick/scan", json={"code": code, "lot_no": lot, "qty": qty}, headers=KHO)


def test_cannot_ship_before_picking(picking):
    order = _submitted(picking, [{"item_id": 1, "qty": 5}])
    r = picking["sal"].post(f"/orders/{order['id']}/ship", headers=KHO)
    assert r.status_code == 409 and "Chưa soạn đủ hàng" in r.json()["detail"]


def test_pick_plan_is_fefo_and_scan_blocks_wrong_item_lot_and_overpick(picking):
    w = picking
    order = _submitted(w, [{"item_id": 1, "qty": 5}])
    plan = w["sal"].post(f"/orders/{order['id']}/pick", headers=KHO).json()
    assert plan["pick_no"].startswith("SH-") and plan["pick_status"] == "PICKING"
    assert [(p["lot_no"], p["bin"], p["qty"]) for p in plan["picks"]] == [("L-A", "A-01", 3), ("L-B", "B-02", 2)]

    r = _scan(w, order, "V2")
    assert r.status_code == 422 and "Lấy nhầm hàng" in r.json()["detail"]
    r = _scan(w, order, "V1", "L-X")
    assert r.status_code == 422 and "Sai lô" in r.json()["detail"] and "kệ A-01" in r.json()["detail"]
    r = _scan(w, order, "V1", "L-B", 3)
    assert r.status_code == 422 and "Lấy dư" in r.json()["detail"]
    assert _scan(w, order, "KHONG-CO").status_code == 422

    assert _scan(w, order, "v1", "L-A", 3).json()["pick_status"] == "PICKING"
    sheet = w["sal"].get(f"/orders/{order['id']}/pick-list/print")
    assert sheet.status_code == 200 and "PHIẾU SOẠN HÀNG" in sheet.text and "L-B" in sheet.text
    done = _scan(w, order, "V1", "L-B", 2).json()
    assert done["pick_status"] == "PICKED"
    assert w["sal"].post(f"/orders/{order['id']}/pick", headers=KHO).status_code == 409  # đã quét, không lập lại ngầm

    shipped = w["sal"].post(f"/orders/{order['id']}/ship", headers=KHO).json()
    assert shipped["status"] == "SHIPPED"
    assert [(x["lot_no"], x["bin"], x["qty"]) for x in shipped["lines"][0]["lots"]] == [("L-A", "A-01", 3), ("L-B", "B-02", 2)]
    events = [e["event"] for e in w["sal"].get(f"/orders/{order['id']}/events").json()]
    assert "PICK_PLANNED" in events and "PICKED" in events


def test_pick_reset_and_replan(picking):
    w = picking
    order = _submitted(w, [{"item_id": 1, "qty": 2}])
    w["sal"].post(f"/orders/{order['id']}/pick", headers=KHO)
    _scan(w, order, "V1", "L-A", 1)
    reset = w["sal"].post(f"/orders/{order['id']}/pick/reset", headers=KHO).json()
    assert all(p["picked_qty"] == 0 for p in reset["picks"])
    again = w["sal"].post(f"/orders/{order['id']}/pick", headers=KHO).json()
    assert again["pick_no"] == reset["pick_no"]  # giữ số phiếu soạn


def test_picked_lot_gone_rolls_back(picking):
    """Lô đã soạn bị lấy mất trước lúc xuất: không xuất lô khác thay vào, hoàn tác và bảo soạn lại."""
    w = picking
    order = _submitted(w, [{"item_id": 1, "qty": 3}])
    w["sal"].post(f"/orders/{order['id']}/pick", headers=KHO)
    _scan(w, order, "V1", "L-A", 3)
    w["inv"].post("/movements/issue", json={"warehouse_id": w["wh"], "item_id": 1, "qty": 2, "lot_no": "L-A"}, headers=KHO)
    before = _stock(w, 1)
    r = w["sal"].post(f"/orders/{order['id']}/ship", headers=KHO)
    assert r.status_code == 409 and "Soạn lại" in r.json()["detail"]
    assert _stock(w, 1) == before


def test_delivery_code_locks_after_five_wrong_tries(world):
    w = world
    order = _submitted(w, [{"item_id": 1, "qty": 1}])
    w["sal"].post(f"/orders/{order['id']}/ship", headers=KHO)
    code = w["sal"].get(f"/orders/{order['id']}/delivery-code", headers=auth_header("BAN_HANG")).json()["delivery_code"]
    wrong = "000000" if code != "000000" else "111111"
    deliver = lambda c: w["sal"].post(f"/orders/{order['id']}/deliver", json={"received_by": "Khách", "delivery_code": c},
                                      headers=auth_header("BAN_HANG"))
    assert [deliver(wrong).status_code for _ in range(5)] == [422] * 5
    assert deliver(code).status_code == 423  # đã khóa, kể cả mã đúng
    assert w["sal"].post(f"/orders/{order['id']}/delivery-code/unlock", headers=KHO).status_code == 403
    assert w["sal"].post(f"/orders/{order['id']}/delivery-code/unlock", headers=auth_header("BAN_HANG")).status_code == 200
    assert deliver(code).json()["delivered"] is True
    inv = w["sal"].get(f"/orders/{order['id']}/invoice/print", headers=auth_header("BAN_HANG")).text
    assert code not in inv  # đã giao: hóa đơn không in mã nữa


def test_invoice_shows_code_only_to_sales(world):
    w = world
    order = _submitted(w, [{"item_id": 1, "qty": 1}])
    w["sal"].post(f"/orders/{order['id']}/ship", headers=KHO)
    code = w["sal"].get(f"/orders/{order['id']}/delivery-code", headers=auth_header("BAN_HANG")).json()["delivery_code"]
    assert "Mã nhận hàng" in w["sal"].get(f"/orders/{order['id']}/invoice/print", headers=auth_header("BAN_HANG")).text
    assert code in w["sal"].get(f"/orders/{order['id']}/invoice/print", headers=auth_header("BAN_HANG")).text
    assert "Mã nhận hàng" not in w["sal"].get(f"/orders/{order['id']}/invoice/print", headers=KHO).text


def test_labels_and_load_scan_block_foreign_package(ship_world):
    w = ship_world
    a = _submitted(w, [{"item_id": 1, "qty": 1}])
    b = _submitted(w, [{"item_id": 1, "qty": 1}])
    ta = w["sal"].post(f"/orders/{a['id']}/ship", json={"method": "SELF", "vehicle_code": "DEMO-TC01", "packages": 2}, headers=KHO).json()["tracking_no"]
    tb = w["sal"].post(f"/orders/{b['id']}/ship", json={"method": "SIM", "packages": 1}, headers=KHO).json()["tracking_no"]
    sh = w["shp"].get(f"/shipments/{ta}").json()
    assert [p["label"] for p in sh["package_list"]] == [f"{ta}-K1", f"{ta}-K2"] and sh["all_loaded"] is False
    assert "delivery_code" not in sh

    scan = lambda t, label: w["shp"].post(f"/shipments/{t}/scan", json={"label": label}, headers=KHO)
    r = scan(ta, f"{tb}-K1")
    assert r.status_code == 409 and "KHÔNG XẾP" in r.json()["detail"] and b["code"] in r.json()["detail"]
    assert scan(ta, "TG-KHONG-CO").status_code == 404
    assert scan(ta, f"{ta}-K1").json()["loaded"] == 1
    assert w["shp"].post(f"/shipments/{ta}/status", json={"status": "OUT_FOR_DELIVERY"}, headers=KHO).status_code == 409
    assert scan(ta, f"{ta.lower()}-k2").json()["all_loaded"] is True
    assert w["shp"].post(f"/shipments/{ta}/status", json={"status": "OUT_FOR_DELIVERY"}, headers=KHO).status_code == 200
    assert scan(ta, f"{ta}-K1").status_code == 409  # đã xuất phát
    pub = [e["status_text"] for e in w["shp"].get(f"/track/{ta}").json()["events"]]
    assert pub == ["Đã tạo vận đơn", "Đang giao"]  # quét kiện, chặn kiện lạ là việc nội bộ, khách không thấy

    labels = w["shp"].get(f"/shipments/{ta}/labels/print")
    assert labels.status_code == 200 and labels.text.count("<svg") == 2 and "1/2" in labels.text and "2/2" in labels.text


def test_failed_self_delivery_returns_exact_lots(ship_world):
    w = ship_world
    w["inv"].post("/movements/receive", json={"warehouse_id": w["wh"], "item_id": 1, "qty": 4, "lot_no": "L-R", "bin": "R-09",
                                              "expiry_date": SOON}, headers=KHO)
    order = _submitted(w, [{"item_id": 1, "qty": 3}])
    o = w["sal"].post(f"/orders/{order['id']}/ship", json={"method": "SELF", "vehicle_code": "DEMO-TC01"}, headers=KHO).json()
    assert [(x["lot_no"], x["bin"]) for x in o["lines"][0]["lots"]] == [("L-R", "R-09")]
    lot_left = lambda: sum(l["qty"] for l in w["inv"].get("/stock/lots", params={"warehouse_id": w["wh"], "item_id": 1}).json()
                           if l["lot_no"] == "L-R")
    assert lot_left() == 1
    t = o["tracking_no"]
    assert w["sal"].post(f"/orders/{order['id']}/return", json={"reason": "x"}, headers=KHO).status_code == 409  # có vận đơn
    _load_all(w, t)
    st = lambda **b: w["shp"].post(f"/shipments/{t}/status", json=b, headers=KHO)
    st(status="OUT_FOR_DELIVERY")
    st(status="FAILED", note="Công trình đóng cửa")
    back = st(status="RETURNED").json()
    assert back["status"] == "RETURNED" and back["sales_synced"] == 1
    after = w["sal"].get(f"/orders/{order['id']}").json()
    assert after["returned"] is True and after["return_no"].startswith("HK-") and "Công trình đóng cửa" in after["return_reason"]
    assert after["lines"][0]["qty_shipped"] == 0 and after["gross_profit"] == 0
    assert lot_left() == 4  # về đúng lô L-R, kệ R-09
    # gọi lại (đồng bộ lại) không nhập trùng
    assert w["shp"].post(f"/shipments/{t}/sync", headers=KHO).status_code == 200
    assert lot_left() == 4
    assert w["sal"].post(f"/orders/{order['id']}/deliver", json={"received_by": "A"}, headers=auth_header("BAN_HANG")).status_code == 409


def test_pickup_order_can_be_returned_by_warehouse(world):
    w = world
    order = _submitted(w, [{"item_id": 2, "qty": 2}])
    before = _stock(w, 2)
    w["sal"].post(f"/orders/{order['id']}/ship", headers=KHO)
    assert _stock(w, 2) == before - 2
    r = w["sal"].post(f"/orders/{order['id']}/return", json={"reason": "Khách không tới lấy"}, headers=KHO)
    assert r.status_code == 200 and r.json()["returned"] is True
    assert _stock(w, 2) == before
    assert w["sal"].post(f"/orders/{order['id']}/return", json={"reason": "lần 2"}, headers=KHO).json()["return_no"] == r.json()["return_no"]
    assert _stock(w, 2) == before
