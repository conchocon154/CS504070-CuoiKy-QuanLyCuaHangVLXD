"""Giao hàng (phiếu xuất kho kiêm giao hàng, xác nhận đã giao) và hóa đơn bán hàng."""

from datetime import date, timedelta

from common.printing import money_words
from tests.conftest import with_vat, auth_header
from tests.test_sales import _order, _stock, world  # noqa: F401  (dùng lại fixture world)

YEAR = date.today().year
SOON = (date.today() + timedelta(days=20)).isoformat()


def _submit_and_ship(world, lines, body=None):
    order = _order(world, lines)
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    return world["sal"].post(f"/orders/{order['id']}/ship", json=body, headers=auth_header("THU_KHO", "thukho"))


def test_money_words():
    assert money_words(8060000) == "Tám triệu không trăm sáu mươi nghìn đồng"
    assert money_words(1005) == "Một nghìn không trăm linh năm đồng"
    assert money_words(91500) == "Chín mươi mốt nghìn năm trăm đồng"
    assert money_words(24000) == "Hai mươi tư nghìn đồng"


def test_ship_records_delivery_invoice_receiver_and_lots(world):
    # 5 cái lô có hạn gần nhập thêm: FEFO phải lấy lô này trước, rồi mới tới tồn không lô
    world["inv"].post("/movements/receive", json={"warehouse_id": world["wh"], "item_id": 1, "qty": 5, "lot_no": "L-SOM",
                                                  "expiry_date": SOON, "bin": "A-01-01"}, headers=auth_header("THU_KHO"))
    r = _submit_and_ship(world, [{"item_id": 1, "qty": 7}],
                         {"receiver_name": "Anh Hùng", "receiver_phone": "0900000009", "delivery_address": "Công trình demo", "note": "Giao giờ hành chính"})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["delivery_no"] == f"PX-{YEAR}-00001" and o["invoice_no"] == f"HD-{YEAR}-00001"
    assert (o["receiver_name"], o["receiver_phone"], o["delivery_address"]) == ("Anh Hùng", "0900000009", "Công trình demo")
    assert [(x["lot_no"], x["bin"], x["qty"]) for x in o["lines"][0]["lots"]] == [("L-SOM", "A-01-01", 5), ("", "", 2)]
    assert o["delivered"] is False
    # chứng từ kho mang số phiếu xuất
    mv = world["inv"].get("/movements", params={"doc_no": o["delivery_no"]}).json()
    assert len(mv) == 1 and mv[0]["direction"] == "OUT" and mv[0]["reference"] == o["code"]


def test_receiver_defaults_to_customer(world):
    o = _submit_and_ship(world, [{"item_id": 1, "qty": 1}]).json()
    assert o["receiver_name"] == "Khách test"


def test_failed_ship_voids_delivery_number_and_issues_no_invoice(world):
    bad = _submit_and_ship(world, [{"item_id": 1, "qty": 1}, {"item_id": 2, "qty": 50}])
    assert bad.status_code == 409
    orders = world["sal"].get("/orders").json()
    failed = next(o for o in orders if o["status"] == "SUBMITTED")
    assert failed["invoice_no"] == "" and failed["delivery_no"] == ""
    events = world["sal"].get(f"/orders/{failed['id']}/events").json()
    assert any(f"PX-{YEAR}-00001 không dùng" in e["detail"] for e in events)
    ok = _submit_and_ship(world, [{"item_id": 1, "qty": 1}]).json()
    assert ok["delivery_no"] == f"PX-{YEAR}-00002" and ok["invoice_no"] == f"HD-{YEAR}-00001"
    assert _stock(world, 1) == 9


def test_confirm_delivery_rules(world):
    order = _order(world, [{"item_id": 1, "qty": 1}])
    sal = world["sal"]
    assert sal.post(f"/orders/{order['id']}/deliver", json={"received_by": "A"}, headers=auth_header("BAN_HANG")).status_code == 409
    sal.post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    sal.post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO"))
    assert sal.post(f"/orders/{order['id']}/deliver", json={"received_by": "A"}, headers=auth_header("MUA_HANG")).status_code == 403
    assert sal.post(f"/orders/{order['id']}/deliver", json={"received_by": " "}, headers=auth_header("BAN_HANG")).status_code == 422
    assert sal.get(f"/orders/{order['id']}/delivery-code", headers=auth_header("THU_KHO")).status_code == 403  # kho không xem mã
    code = sal.get(f"/orders/{order['id']}/delivery-code", headers=auth_header("BAN_HANG")).json()["delivery_code"]
    assert len(code) == 6 and code.isdigit() and "delivery_code" not in sal.get(f"/orders/{order['id']}").json()
    wrong = "000000" if code != "000000" else "111111"
    r = sal.post(f"/orders/{order['id']}/deliver", json={"received_by": "Chị Lan", "delivery_code": wrong}, headers=auth_header("BAN_HANG"))
    assert r.status_code == 422 and "Sai mã nhận hàng" in r.json()["detail"]
    done = sal.post(f"/orders/{order['id']}/deliver", json={"received_by": "Chị Lan", "delivery_code": code},
                    headers=auth_header("BAN_HANG")).json()
    assert done["delivered"] is True and done["received_by"] == "Chị Lan" and done["status"] == "SHIPPED"
    assert sal.post(f"/orders/{order['id']}/deliver", json={"received_by": "B"}, headers=auth_header("BAN_HANG")).status_code == 409


def test_print_delivery_note_and_invoice(world):
    o = _submit_and_ship(world, [{"item_id": 1, "qty": 4}, {"item_id": 2, "qty": 2}]).json()
    note = world["sal"].get(f"/orders/{o['id']}/delivery-note/print")
    assert note.status_code == 200 and "PHIẾU XUẤT KHO KIÊM GIAO HÀNG" in note.text and o["delivery_no"] in note.text
    assert "Vật tư 1" in note.text and "Người nhận hàng" in note.text
    inv = world["sal"].get(f"/orders/{o['id']}/invoice/print")
    total = with_vat(4 * 1200 + 2 * 2400)  # hóa đơn ghi số tiền đã gồm thuế GTGT
    assert inv.status_code == 200 and o["invoice_no"] in inv.text and money_words(total) in inv.text
    assert "TỔNG TIỀN THANH TOÁN" in inv.text and "Thuế suất GTGT" in inv.text
    assert "Không thay thế hóa đơn điện tử" in inv.text


def test_cannot_print_before_ship(world):
    order = _order(world, [{"item_id": 1, "qty": 1}])
    assert world["sal"].get(f"/orders/{order['id']}/invoice/print").status_code == 409
    assert world["sal"].get(f"/orders/{order['id']}/delivery-note/print").status_code == 409
