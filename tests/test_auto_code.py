"""Tự sinh mã vật tư: nhập tên hàng (khi tạo vật tư hoặc khi lập đơn mua), hệ thống cấp mã và chặn trùng hàng."""

from fastapi.testclient import TestClient

import catalog_service.main as catalog
import purchasing_service.main as pur
from common.codes import code_prefix, name_key
from tests.conftest import auth_header

VALID_EAN = "2000000000039"


def test_prefix_and_name_key():
    assert code_prefix("Xi măng PCB30 bao 50 kg") == "XM"
    assert code_prefix("Dây điện CV 1,5 mm²") == "DAY"
    assert code_prefix("Đá 1x2") == "DA"
    assert code_prefix("Bồn nước inox 1000 L") == "VT"
    assert code_prefix("Bồn nước inox", "Thép") == "THEP"  # tên không đoán được thì theo nhóm hàng
    assert name_key("Xi măng PCB30", "Bao") == name_key("xi mang  pcb 30", "bao")


def test_blank_code_gets_next_number_per_group():
    with TestClient(catalog.app, headers=auth_header("THU_KHO")) as c:
        a = c.post("/items", json={"name": "Xi măng PCB30", "unit": "bao"}).json()
        b = c.post("/items", json={"code": "", "name": "Xi măng trắng", "unit": "bao"}).json()
        d = c.post("/items", json={"name": "Dây điện CV 4.0", "unit": "m"}).json()
        assert (a["code"], b["code"], d["code"]) == ("XM-0001", "XM-0002", "DAY-0001")


def test_auto_number_skips_code_typed_by_hand():
    with TestClient(catalog.app, headers=auth_header("THU_KHO")) as c:
        assert c.post("/items", json={"code": "xm-0001", "name": "Xi măng nhập tay", "unit": "bao"}).status_code == 201
        assert c.post("/items", json={"name": "Xi măng PCB30", "unit": "bao"}).json()["code"] == "XM-0002"


def test_same_name_and_unit_is_the_same_item():
    with TestClient(catalog.app, headers=auth_header("THU_KHO")) as c:
        c.post("/items", json={"name": "Xi măng PCB30 bao 50 kg", "unit": "bao"})
        r = c.post("/items", json={"name": "xi mang pcb 30  bao 50kg", "unit": "Bao"})
        assert r.status_code == 409 and "XM-0001" in r.json()["detail"]
        # cùng tên nhưng khác đơn vị là món khác
        assert c.post("/items", json={"name": "Xi măng PCB30 bao 50 kg", "unit": "tấn"}).status_code == 201


def test_resolve_reuses_or_creates():
    with TestClient(catalog.app, headers=auth_header("MUA_HANG")) as c:
        first = c.post("/items/resolve", json={"name": "Ốc vít M10", "unit": "cái", "barcode": VALID_EAN, "unit_price": 1500})
        assert first.status_code == 201 and first.json()["created"] is True and first.json()["item"]["code"] == "OC-0001"
        by_name = c.post("/items/resolve", json={"name": "oc vit m10", "unit": "CÁI"})
        assert by_name.status_code == 200 and by_name.json()["matched_by"] == "name"
        by_bar = c.post("/items/resolve", json={"name": "Tên khác hẳn", "unit": "hộp", "barcode": VALID_EAN})
        assert by_bar.status_code == 200 and by_bar.json()["matched_by"] == "barcode"
        assert by_bar.json()["item"]["code"] == "OC-0001"
        # mua hàng được khai báo hàng mới qua resolve, nhưng không được tạo vật tư thẳng
        assert c.post("/items", json={"name": "Đinh 5 phân", "unit": "kg"}).status_code == 403


def test_resolve_refuses_barcode_of_inactive_item():
    with TestClient(catalog.app, headers=auth_header("THU_KHO")) as c:
        item = c.post("/items", json={"name": "Ốc vít M10", "unit": "cái", "barcode": VALID_EAN}).json()
        c.delete(f"/items/{item['id']}")
        r = c.post("/items/resolve", json={"name": "Ốc vít M10", "unit": "cái", "barcode": VALID_EAN})
        assert r.status_code == 422


def test_purchase_order_with_new_item_names_gets_codes(monkeypatch, routed_http):
    monkeypatch.setattr(pur, "_check_warehouse", lambda wh_id: None)
    with TestClient(catalog.app) as cat, TestClient(pur.app, headers=auth_header("MUA_HANG")) as c:
        routed_http({pur.CATALOG_URL: cat})
        sup = c.post("/suppliers", json={"code": "NCC-T", "name": "NCC test"}).json()
        body = {"supplier_id": sup["id"], "warehouse_id": 1, "lines": [
            {"new_item": {"name": "Xi măng PCB30 bao 50 kg", "unit": "bao", "track_lot": True}, "qty": 40, "unit_price": 88000},
            {"new_item": {"name": "Dây điện CV 1,5 mm²", "unit": "m", "barcode": VALID_EAN}, "qty": 200, "unit_price": 6500},
        ]}
        r = c.post("/orders", json=body)
        assert r.status_code == 201, r.text
        order = r.json()
        assert [(n["code"], n["created"]) for n in order["new_items"]] == [("XM-0001", True), ("DAY-0001", True)]
        assert order["total"] == 40 * 88000 + 200 * 6500
        assert cat.get(f"/items/{order['lines'][0]['item_id']}").json()["track_lot"] is True

        # đơn sau gõ lại cùng tên (khác dấu, khác khoảng trắng): dùng lại mã cũ, không sinh mã mới
        again = c.post("/orders", json={**body, "lines": [
            {"new_item": {"name": "xi mang pcb30 bao 50kg", "unit": "bao"}, "qty": 10}]}).json()
        assert again["new_items"] == [{"line": 1, "code": "XM-0001", "name": "Xi măng PCB30 bao 50 kg",
                                       "created": False, "matched_by": "name"}]
        assert again["lines"][0]["unit_price"] == 88000  # đơn giá lấy theo catalog
        assert len(cat.get("/items").json()) == 2


def test_order_line_needs_exactly_one_item_source(monkeypatch):
    monkeypatch.setattr(pur, "_check_warehouse", lambda wh_id: None)
    with TestClient(pur.app, headers=auth_header("MUA_HANG")) as c:
        sup = c.post("/suppliers", json={"code": "NCC-T", "name": "NCC test"}).json()
        both = {"item_id": 1, "new_item": {"name": "Đá 1x2", "unit": "m3"}, "qty": 1}
        neither = {"qty": 1}
        for line in (both, neither):
            assert c.post("/orders", json={"supplier_id": sup["id"], "warehouse_id": 1, "lines": [line]}).status_code == 422
