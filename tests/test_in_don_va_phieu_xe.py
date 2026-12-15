"""In đơn đặt hàng khi khách đặt, in phiếu giao hàng cho xe (một vận đơn) và bảng kê chuyến xe (nhiều vận đơn của một xe)."""

from common.printing import money, money_words
from tests.conftest import auth_header, with_vat
from tests.test_sales import _order, world  # noqa: F401
from tests.test_shipping import _load_all, _ship, ship_world  # noqa: F401


def test_order_print_from_draft_to_cancelled(world):
    order = _order(world, [{"item_id": 1, "qty": 2}, {"item_id": 2, "qty": 1}])
    html = world["sal"].get(f"/orders/{order['id']}/print").text
    assert "ĐƠN ĐẶT HÀNG" in html and order["code"] in html and "Khách test" in html
    assert "Vật tư 1" in html and "Vật tư 2" in html
    # 2 × 1.200 + 1 × 2.400 = 4.800 chưa thuế; bằng chữ là tổng đã gồm thuế GTGT
    assert "4.800" in html and money_words(with_vat(4800)) in html and "Nháp" in html
    assert "ĐƠN ĐÃ HỦY" not in html
    world["sal"].post(f"/orders/{order['id']}/cancel", headers=auth_header("BAN_HANG"))
    assert "ĐƠN ĐÃ HỦY" in world["sal"].get(f"/orders/{order['id']}/print").text
    assert world["sal"].get("/orders/99999/print").status_code == 404


def test_delivery_summary_only_after_ship_and_hides_price(world):
    order = _order(world, [{"item_id": 1, "qty": 3}])
    assert world["sal"].get(f"/orders/{order['id']}/delivery-summary", headers=auth_header("THU_KHO")).status_code == 409
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO"))
    s = world["sal"].get(f"/orders/{order['id']}/delivery-summary", headers=auth_header("THU_KHO")).json()
    assert s["delivery_no"].startswith("PX-") and s["lines"] == [{"code": "V1", "name": "Vật tư 1", "unit": "cái", "qty": 3}]
    assert "price" not in str(s)
    # thủ kho, bán hàng được xem; vai trò khác thì không
    assert world["sal"].get(f"/orders/{order['id']}/delivery-summary", headers=auth_header("KE_TOAN")).status_code == 403


def test_trip_sheet_for_one_shipment(ship_world):
    w = ship_world
    _, r = _ship(w, {"method": "SELF", "vehicle_code": "DEMO-TC01", "receiver_name": "Nguyễn Văn Hùng",
                     "receiver_phone": "0901234567", "delivery_address": "Công trình demo", "packages": 2, "cod": True})
    t = r.json()["tracking_no"]
    res = w["shp"].get(f"/shipments/{t}/trip-sheet/print", headers=auth_header("THU_KHO"))
    assert res.status_code == 200
    html = res.text
    assert "PHIẾU GIAO HÀNG CHO XE" in html and "Tài xế demo" in html and "DEMO-TC01" in html
    # tài xế cần đủ tên, số điện thoại, địa chỉ (khác trang tra cứu công khai)
    assert "Nguyễn Văn Hùng" in html and "0901234567" in html and "Công trình demo" in html
    assert f"{t}-K1" in html and f"{t}-K2" in html and "Vật tư 1" in html and "PX-" in html
    assert f"THU HỘ {money(with_vat(2400))} đ" in html  # 2 × 1.200, thu hộ cả thuế GTGT
    assert "Không giao được" in html
    # mã nhận hàng không bao giờ in cho xe
    code = w["sal"].get(f"/orders/{r.json()['id']}/delivery-code", headers=auth_header("BAN_HANG")).json()["delivery_code"]
    assert code not in html
    # có thông tin cá nhân nên chỉ kho, bán hàng in được
    assert w["shp"].get(f"/shipments/{t}/trip-sheet/print", headers=auth_header("KE_TOAN")).status_code == 403
    assert w["shp"].get(f"/shipments/{t}/trip-sheet/print").status_code == 401


def test_carrier_handover_sheet_has_no_vehicle(ship_world):
    w = ship_world
    _, r = _ship(w, {"method": "SIM", "receiver_name": "Chị Lan", "receiver_phone": "0912000111", "delivery_address": "Q.7"})
    html = w["shp"].get(f"/shipments/{r.json()['tracking_no']}/trip-sheet/print", headers=auth_header("BAN_HANG")).text
    assert "PHIẾU BÀN GIAO HÀNG CHO HÃNG VẬN CHUYỂN" in html and "Hãng vận chuyển mô phỏng" in html


def test_vehicle_trip_lists_open_shipments_only(ship_world):
    w = ship_world
    body = {"method": "SELF", "vehicle_code": "DEMO-TC01", "receiver_name": "Anh A", "delivery_address": "Điểm A"}
    _, r1 = _ship(w, body)
    _, r2 = _ship(w, body | {"receiver_name": "Anh B", "delivery_address": "Điểm B"})
    t1, t2 = r1.json()["tracking_no"], r2.json()["tracking_no"]
    get = lambda: w["shp"].get("/vehicles/demo-tc01/trip-sheet/print", headers=auth_header("THU_KHO"))
    html = get().text
    assert "BẢNG KÊ GIAO HÀNG THEO CHUYẾN XE" in html and "Số điểm giao:</b> 2" in html
    assert html.index(t1) < html.index(t2) and "Điểm B" in html
    # giao xong vận đơn 1 thì bảng kê chỉ còn vận đơn 2
    _load_all(w, t1)
    st = lambda b: w["shp"].post(f"/shipments/{t1}/status", json=b, headers=auth_header("THU_KHO"))
    assert st({"status": "OUT_FOR_DELIVERY"}).status_code == 200
    code = w["sal"].get(f"/orders/{r1.json()['id']}/delivery-code", headers=auth_header("BAN_HANG")).json()["delivery_code"]
    assert st({"status": "DELIVERED", "received_by": "Anh A", "delivery_code": code}).status_code == 200
    html = get().text
    assert t1 not in html and t2 in html and "Số điểm giao:</b> 1" in html
    assert w["shp"].get("/vehicles/KHONG-CO/trip-sheet/print", headers=auth_header("THU_KHO")).status_code == 404
