"""Vận chuyển: tự giao bằng xe của mình, gửi hãng vận chuyển mô phỏng, tra cứu vận đơn công khai, báo đơn bán khi giao xong."""

import pytest
from fastapi.testclient import TestClient

import shipping_service.main as shp
from gateway.app import app as gateway_app
from tests.conftest import auth_header, with_vat
from tests.test_sales import _order, world  # noqa: F401

SHIPPING = "http://127.0.0.1:9107"


@pytest.fixture
def ship_world(world, routed_http):
    """Thêm shipping vào thế giới test của sales; sales gọi shipping và shipping gọi lại sales trong cùng tiến trình."""
    import tests.test_sales as ts
    with TestClient(shp.app) as c_shp:
        routed_http({ts.CATALOG: world["cat"], ts.INVENTORY: world["inv"], ts.SALES: world["sal"], SHIPPING: c_shp})
        r = c_shp.post("/vehicles", json={"code": "demo-tc01", "type_code": "XE-TAI-CAU", "driver_name": "Tài xế demo"},
                       headers=auth_header("THU_KHO"))
        assert r.status_code == 201, r.text
        yield {**world, "shp": c_shp}


def _ship(w, body):
    order = _order(w, [{"item_id": 1, "qty": 2}])
    w["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    return order, w["sal"].post(f"/orders/{order['id']}/ship", json=body, headers=auth_header("THU_KHO", "thukho"))


def _load_all(w, t):
    """Quét đủ nhãn kiện lên xe / bàn giao hãng."""
    for p in w["shp"].get(f"/shipments/{t}").json()["package_list"]:
        assert w["shp"].post(f"/shipments/{t}/scan", json={"label": p["label"]}, headers=auth_header("THU_KHO")).status_code == 200


def _code(w, order):
    return w["sal"].get(f"/orders/{order['id']}/delivery-code", headers=auth_header("BAN_HANG")).json()["delivery_code"]


def test_vehicle_types_come_from_ttp_fleet_page(ship_world):
    types = ship_world["shp"].get("/vehicle-types").json()
    assert [t["code"] for t in types] == ["XE-BEN", "XE-CAU-CD", "XE-DAU-KEO", "XE-TAI-CAU"]
    assert all(t["source"] == "https://thuanthanhphong.com/doi-xe/" for t in types)
    assert ship_world["shp"].post("/vehicles", json={"code": "X1", "type_code": "XE-LU"}, headers=auth_header("THU_KHO")).status_code == 422


def test_self_delivery_flow_and_sales_is_told(ship_world):
    w = ship_world
    order, r = _ship(w, {"method": "SELF", "vehicle_code": "DEMO-TC01", "receiver_name": "Nguyễn Văn Hùng",
                         "receiver_phone": "0901234567", "delivery_address": "Công trình demo"})
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["ship_method"] == "SELF" and o["tracking_no"].startswith("TG") and o["shipment_error"] == ""
    t = o["tracking_no"]
    sh = w["shp"].get(f"/shipments/{t}").json()
    assert sh["status"] == "CREATED" and sh["vehicle_code"] == "DEMO-TC01" and sh["driver_name"] == "Tài xế demo"
    st = lambda **b: w["shp"].post(f"/shipments/{t}/status", json=b, headers=auth_header("THU_KHO"))
    assert st(status="DELIVERED", received_by="A").status_code == 409          # chưa xuất phát
    assert st(status="OUT_FOR_DELIVERY").status_code == 409                     # chưa quét kiện lên xe
    _load_all(w, t)
    assert st(status="OUT_FOR_DELIVERY").status_code == 200
    assert st(status="FAILED").status_code == 422                                # thiếu lý do
    assert st(status="DELIVERED").status_code == 422                             # thiếu người nhận
    assert st(status="DELIVERED", received_by="Anh Hùng").status_code == 422      # thiếu mã nhận hàng
    done = st(status="DELIVERED", received_by="Anh Hùng", delivery_code=_code(w, order)).json()
    assert done["status"] == "DELIVERED" and done["sales_synced"] == 1
    after = w["sal"].get(f"/orders/{order['id']}").json()
    assert after["delivered"] is True and after["received_by"] == "Anh Hùng"
    events = [e["actor"] for e in w["sal"].get(f"/orders/{order['id']}/events").json() if e["event"] == "DELIVERED"]
    assert events == ["svc-shipping"]


def test_wrong_vehicle_blocks_before_stock_moves(ship_world):
    w = ship_world
    before = w["inv"].get("/stock", params={"warehouse_id": w["wh"], "item_id": 1}).json()[0]["qty"]
    order, r = _ship(w, {"method": "SELF", "vehicle_code": "KHONG-CO"})
    assert r.status_code == 422
    assert w["inv"].get("/stock", params={"warehouse_id": w["wh"], "item_id": 1}).json()[0]["qty"] == before
    assert w["sal"].get(f"/orders/{order['id']}").json()["status"] == "SUBMITTED"


def test_simulated_carrier_timeline_cod_and_public_tracking(ship_world):
    w = ship_world
    order, r = _ship(w, {"method": "SIM", "cod": True, "receiver_name": "Trần Thị Lan", "receiver_phone": "0912 345 678",
                         "delivery_address": "Số 1 đường Demo"})
    o = r.json()
    t = o["tracking_no"]
    assert t.startswith("SIM") and len(t) == 12
    sh = w["shp"].get(f"/shipments/{t}").json()
    assert sh["cod_amount"] == with_vat(2 * 1200) and sh["carrier"] == "Hãng vận chuyển mô phỏng"
    sim = lambda outcome="next": w["shp"].post(f"/shipments/{t}/simulate", json={"outcome": outcome}, headers=auth_header("THU_KHO"))
    assert sim("fail").status_code == 409                                         # chưa đang giao
    assert sim().status_code == 409                                               # chưa bàn giao đủ kiện cho hãng
    _load_all(w, t)
    assert [sim().json()["status"] for _ in range(3)] == ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY"]
    assert sim("fail").json()["status"] == "FAILED"
    assert w["sal"].get(f"/orders/{order['id']}").json()["delivered"] is False
    assert sim().json()["status"] == "OUT_FOR_DELIVERY"
    assert sim().status_code == 422                                               # bưu tá chưa có mã nhận hàng
    assert w["shp"].post(f"/shipments/{t}/simulate", json={"delivery_code": _code(w, order)},
                         headers=auth_header("THU_KHO")).json()["status"] == "DELIVERED"  # giao lại thành công
    assert w["sal"].get(f"/orders/{order['id']}").json()["delivered"] is True
    assert sim().status_code == 409                                               # đã kết thúc
    # thủ kho không tự bấm trạng thái thay hãng
    assert w["shp"].post(f"/shipments/{t}/status", json={"status": "RETURNED"}, headers=auth_header("THU_KHO")).status_code == 409

    # tra cứu công khai qua gateway: không cần token, che bớt tên, số điện thoại, không có địa chỉ
    import httpx

    def to_shipping(req: httpx.Request) -> httpx.Response:
        r = w["shp"].request(req.method, req.url.path, headers={k: v for k, v in req.headers.items() if k == "authorization"})
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": r.headers.get("content-type", "")})

    with TestClient(gateway_app) as gw:
        gateway_app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(to_shipping))
        pub = gw.get(f"/api/shipping/track/{t}")
        assert pub.status_code == 200
        body = pub.json()
        assert body["receiver"] == "T. T. Lan" and body["receiver_phone"] == "091****678"
        assert "Số 1 đường Demo" not in pub.text and "address" not in body
        assert [e["status_text"] for e in body["events"]][-1] == "Giao thành công"
        assert gw.get(f"/api/shipping/shipments/{t}").status_code == 401           # chi tiết đầy đủ vẫn cần đăng nhập


def test_pickup_needs_no_shipment_and_retry_creates_one(ship_world):
    w = ship_world
    order, r = _ship(w, {"method": "PICKUP"})
    assert r.json()["tracking_no"] == "" and r.json()["ship_method"] == "PICKUP"
    again = w["sal"].post(f"/orders/{order['id']}/shipment", json={"method": "SIM"}, headers=auth_header("THU_KHO"))
    assert again.status_code == 200 and again.json()["tracking_no"].startswith("SIM")
    assert w["sal"].post(f"/orders/{order['id']}/shipment", json={"method": "SIM"}, headers=auth_header("THU_KHO")).status_code == 409


def test_shipping_down_keeps_order_shipped_with_error(ship_world, monkeypatch):
    import httpx
    import sales_service.main as sal
    w = ship_world
    real_post = httpx.post

    def no_shipping(url, *a, **k):
        if url.startswith(SHIPPING):
            raise httpx.ConnectError("mất kết nối")
        return real_post(url, *a, **k)

    monkeypatch.setattr(sal.httpx, "post", no_shipping)
    order, r = _ship(w, {"method": "SIM"})
    o = r.json()
    assert o["status"] == "SHIPPED" and o["tracking_no"] == "" and "không phản hồi" in o["shipment_error"]
