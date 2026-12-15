"""Quy tắc mã: chuẩn hóa mã nghiệp vụ, mã vạch GTIN, tra mã chính xác, không đổi mã, số chứng từ liên tục."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from catalog_service.main import app as catalog_app
from common.codes import gtin_check_digit, next_doc_number, normalize_code, normalize_gtin
from tests.conftest import auth_header

# EAN-13 dải 20-29 của GS1 (mã nội bộ, không trùng sản phẩm bán lẻ thật): chữ số kiểm tra là 5
VALID_EAN = "2000000000015"


def _item(code, **extra):
    # Tên theo mã để mỗi vật tư là một món hàng khác nhau (cùng tên + đơn vị bị coi là trùng hàng)
    body = {"code": code, "name": f"Ống PVC {code}", "unit": "m", "category": "Điện nước"}
    body.update(extra)
    return body


@pytest.mark.parametrize("raw,expected", [(" ong-pvc27 ", "ONG-PVC27"), ("xm.pcb40", "XM.PCB40"), ("A_1", "A_1")])
def test_normalize_code_accepts_and_uppercases(raw, expected):
    assert normalize_code(raw) == expected


@pytest.mark.parametrize("raw", ["ỐNG-27", "ONG 27", "-ONG", "ONG/27", ""])
def test_normalize_code_rejects_ambiguous(raw):
    with pytest.raises(ValueError):
        normalize_code(raw)


def test_gtin_check_digit():
    assert gtin_check_digit(VALID_EAN[:-1]) == 5
    assert normalize_gtin(VALID_EAN) == VALID_EAN
    assert normalize_gtin("  ") is None
    with pytest.raises(ValueError):
        normalize_gtin("2000000000010")  # gõ nhầm chữ số cuối
    with pytest.raises(ValueError):
        normalize_gtin("20000000")  # đủ 8 số nhưng sai chữ số kiểm tra
    with pytest.raises(ValueError):
        normalize_gtin("ABC")


def test_create_item_rejects_bad_code_and_barcode():
    with TestClient(catalog_app, headers=auth_header("THU_KHO")) as c:
        assert c.post("/items", json=_item("ỐNG 27")).status_code == 422
        assert c.post("/items", json=_item("ONG-27", barcode="4006381333930")).status_code == 422


def test_lookup_is_exact_and_accepts_barcode():
    with TestClient(catalog_app, headers=auth_header("THU_KHO")) as c:
        c.post("/items", json=_item("OC-M6"))
        c.post("/items", json=_item("OC-M60", barcode=VALID_EAN))
        # tìm kiếm khớp một phần trả cả hai, tra mã chỉ trả đúng một
        assert len(c.get("/items", params={"q": "OC-M6"}).json()) == 2
        assert c.get("/items/lookup/oc-m6").json()["code"] == "OC-M6"
        assert c.get(f"/items/lookup/{VALID_EAN}").json()["code"] == "OC-M60"
        assert c.get("/items/lookup/OC-M7").status_code == 404


def test_barcode_belongs_to_one_item_only():
    with TestClient(catalog_app, headers=auth_header("THU_KHO")) as c:
        assert c.post("/items", json=_item("A-1", barcode=VALID_EAN)).status_code == 201
        r = c.post("/items", json=_item("A-2", barcode=VALID_EAN))
        assert r.status_code == 409 and "A-1" in r.json()["detail"]


def test_code_cannot_change_but_other_fields_can():
    with TestClient(catalog_app, headers=auth_header("THU_KHO")) as c:
        item = c.post("/items", json=_item("THEP-D10")).json()
        r = c.put(f"/items/{item['id']}", json=_item("THEP-D12"))
        assert r.status_code == 409
        r = c.put(f"/items/{item['id']}", json=_item("thep-d10", name="Thép cuộn phi 10", barcode=VALID_EAN))
        assert r.status_code == 200
        assert r.json()["name"] == "Thép cuộn phi 10" and r.json()["barcode"] == VALID_EAN


def test_code_of_inactive_item_is_not_reused():
    with TestClient(catalog_app, headers=auth_header("THU_KHO")) as c:
        item = c.post("/items", json=_item("CU-1")).json()
        c.delete(f"/items/{item['id']}")
        assert c.post("/items", json=_item("CU-1")).status_code == 409
        # vẫn tra được để đọc chứng từ cũ
        assert c.get("/items/lookup/CU-1").json()["active"] is False


def test_doc_numbers_are_sequential_per_year_and_roll_back_with_order():
    conn = sqlite3.connect(":memory:")
    assert next_doc_number(conn, "PO", 2026) == "PO-2026-00001"
    assert next_doc_number(conn, "PO", 2026) == "PO-2026-00002"
    assert next_doc_number(conn, "SO", 2026) == "SO-2026-00001"
    assert next_doc_number(conn, "PO", 2027) == "PO-2027-00001"
    conn.commit()
    next_doc_number(conn, "PO", 2026)  # đơn tạo lỗi, giao dịch hoàn tác
    conn.rollback()
    assert next_doc_number(conn, "PO", 2026) == "PO-2026-00003"  # không nhảy số
