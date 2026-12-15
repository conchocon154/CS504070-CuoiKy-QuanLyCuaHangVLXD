"""Thuế GTGT: 10% được giảm còn 8% từ 01/7/2025 đến hết 31/12/2026 (NQ 204/2025/QH15, NĐ 174/2025/NĐ-CP),
trừ sản phẩm kim loại và khai khoáng (Phụ lục I). Giá trong hệ thống là giá chưa thuế."""

from datetime import date

from common.tax import effective_rate, summarize
from tests.conftest import auth_header, with_vat
from tests.test_sales import _order, world  # noqa: F401


def test_rate_depends_on_date_and_appendix():
    assert effective_rate(10, True, date(2025, 6, 30)) == 10
    assert effective_rate(10, True, date(2025, 7, 1)) == 8
    assert effective_rate(10, True, date(2026, 12, 31)) == 8
    assert effective_rate(10, True, date(2027, 1, 1)) == 10       # hết thời gian giảm, không phải sửa danh mục
    assert effective_rate(10, False, date(2026, 12, 8)) == 10     # thép, cát: Phụ lục I, không giảm
    assert effective_rate(5, True, date(2026, 12, 8)) == 5        # chỉ giảm hàng 10%
    s = summarize([(4800, 8), (37000, 10), (1001, 8)])
    assert s["by_rate"] == [{"rate": 10, "amount": 37000, "vat": 3700}, {"rate": 8, "amount": 5801, "vat": 464}]
    assert (s["subtotal"], s["vat"], s["total"]) == (42801, 4164, 46965)


def test_catalog_vat_fields(world):
    cat = world["cat"]
    v1 = cat.get("/items/1").json()
    assert v1["vat_rate"] == 10 and v1["vat_reducible"] is True     # mặc định: 10%, được giảm
    steel = cat.post("/items", json={"code": "THEP-T", "name": "Thép test", "unit": "kg", "unit_price": 18500,
                                     "vat_reducible": False}).json()
    assert steel["vat_rate_now"] == 10
    # sửa giá mà không gửi trường thuế thì giữ nguyên phân loại thuế
    body = {k: steel[k] for k in ("code", "name", "unit", "category", "min_stock", "barcode", "track_lot")} | {"unit_price": 19000}
    assert cat.put(f"/items/{steel['id']}", json=body).json()["vat_reducible"] is False
    assert cat.post("/items", json={"name": "Hàng lạ", "unit": "cái", "vat_rate": 8}).status_code == 422  # 8% không phải thuế suất gốc


def _steel(world):
    return world["cat"].post("/items", json={"code": "THEP-T", "name": "Thép test", "unit": "kg", "unit_price": 1000,
                                             "vat_reducible": False}).json()["id"]


def test_order_mixed_rates_in_reduction_period(world, monkeypatch):
    monkeypatch.setenv("VAT_TODAY", "2026-12-08")
    order = _order(world, [{"item_id": 1, "qty": 2}, {"item_id": _steel(world), "qty": 10}])
    assert [l["vat_rate_applied"] for l in order["lines"]] == [8, 10]
    # 2 × 1.200 = 2.400 chịu 8% → 192; 10 × 1.200 = 12.000 chịu 10% → 1.200
    assert order["total"] == 14400 and order["vat"] == 1392 and order["total_payable"] == 15792
    html = world["sal"].get(f"/orders/{order['id']}/print").text
    assert "Tiền thuế GTGT 8%" in html and "Tiền thuế GTGT 10%" in html and "15.792" in html
    assert "Nghị quyết 204/2025/QH15" in html and "Mười lăm nghìn bảy trăm chín mươi hai đồng" in html


def test_order_after_reduction_ends(world, monkeypatch):
    monkeypatch.setenv("VAT_TODAY", "2027-01-02")
    order = _order(world, [{"item_id": 1, "qty": 2}])
    assert order["lines"][0]["vat_rate_applied"] == 10 and order["total_payable"] == 2640
    html = world["sal"].get(f"/orders/{order['id']}/print").text
    assert "Tiền thuế GTGT 10%" in html and "Nghị quyết 204" not in html


def test_shipped_order_taxed_at_ship_date(world, monkeypatch):
    order = _order(world, [{"item_id": 1, "qty": 4}])
    world["sal"].post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG"))
    shipped = world["sal"].post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO")).json()
    # hóa đơn chốt theo ngày xuất kho, xem lại sau này vẫn ra số cũ
    monkeypatch.setenv("VAT_TODAY", "2030-01-01")
    o = world["sal"].get(f"/orders/{order['id']}").json()
    assert o["tax_date"] == shipped["shipped_at"][:10]
    assert o["shipped_payable"] == with_vat(4800) and o["gross_profit"] == 4 * 200   # lợi nhuận tính trên giá chưa thuế
