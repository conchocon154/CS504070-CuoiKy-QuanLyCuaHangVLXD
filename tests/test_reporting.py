"""Báo cáo tổng hợp: dữ liệu đi qua API thật của các service (ghép bằng định tuyến trong tiến trình)."""

import pytest
from fastapi.testclient import TestClient

import catalog_service.main as cat
import inventory_service.main as inv
import purchasing_service.main as pur
import reporting_service.main as rep
import sales_service.main as sal
from tests.conftest import auth_header

CATALOG = "http://127.0.0.1:9101"
INVENTORY = "http://127.0.0.1:9102"
PURCHASING = "http://127.0.0.1:9103"
SALES = "http://127.0.0.1:9105"
REPORTING = "http://127.0.0.1:9106"


@pytest.fixture
def world(routed_http):
    with TestClient(cat.app) as c_cat, TestClient(inv.app) as c_inv, TestClient(pur.app) as c_pur, \
         TestClient(sal.app) as c_sal, TestClient(rep.app) as c_rep:
        routed_http({CATALOG: c_cat, INVENTORY: c_inv, PURCHASING: c_pur, SALES: c_sal, REPORTING: c_rep})
        c_cat.post("/items", json={"code": "A1", "name": "Hàng A", "unit": "cái", "unit_price": 1000},
                   headers=auth_header("ADMIN"))
        c_cat.post("/items", json={"code": "B1", "name": "Hàng B", "unit": "cái", "unit_price": 100},
                   headers=auth_header("ADMIN"))
        c_inv.post("/warehouses", json={"code": "KHO-R", "name": "Kho báo cáo"}, headers=auth_header("THU_KHO"))
        wh = [w for w in c_inv.get("/warehouses").json() if w["code"] == "KHO-R"][0]["id"]
        c_inv.post("/movements/receive", json={"warehouse_id": wh, "item_id": 1, "qty": 10},
                   headers=auth_header("THU_KHO"))
        c_inv.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 50},
                   headers=auth_header("THU_KHO"))
        cust = c_sal.post("/customers", json={"code": "KH-R", "name": "Khách báo cáo"},
                          headers=auth_header("BAN_HANG")).json()
        sup = c_pur.post("/suppliers", json={"code": "NCC-R", "name": "NCC báo cáo"},
                         headers=auth_header("MUA_HANG")).json()
        # Một đơn bán giao xong: 3 × A (doanh thu 1.200 mỗi cái, giá vốn 1.000)
        so = c_sal.post("/orders", json={"customer_id": cust["id"], "warehouse_id": wh,
                                         "lines": [{"item_id": 1, "qty": 3}]},
                        headers=auth_header("BAN_HANG")).json()
        c_sal.post(f"/orders/{so['id']}/submit", headers=auth_header("BAN_HANG"))
        c_sal.post(f"/orders/{so['id']}/ship", headers=auth_header("THU_KHO", "thukho"))
        # Một đơn mua nhận đủ, và một đơn lớn đang chờ duyệt
        po = c_pur.post("/orders", json={"supplier_id": sup["id"], "warehouse_id": wh,
                                         "lines": [{"item_id": 2, "qty": 5}]},
                        headers=auth_header("MUA_HANG")).json()
        c_pur.post(f"/orders/{po['id']}/confirm", headers=auth_header("MUA_HANG"))
        c_pur.post(f"/orders/{po['id']}/receive", headers=auth_header("THU_KHO"),
                   json={"lines": [{"line_id": po["lines"][0]["id"], "qty": 5}]})
        big = c_pur.post("/orders", json={"supplier_id": sup["id"], "warehouse_id": wh,
                                          "lines": [{"item_id": 1, "qty": 20000}]},
                         headers=auth_header("MUA_HANG")).json()
        c_pur.post(f"/orders/{big['id']}/confirm", headers=auth_header("MUA_HANG"))
        yield {"rep": c_rep, "sal": c_sal, "wh": wh, "customer": cust["id"]}


def test_reports_require_management_or_accounting_role(world):
    rep = world["rep"]
    assert rep.get("/reports/overview").status_code == 401
    assert rep.get("/reports/overview", headers=auth_header("THU_KHO")).status_code == 403
    assert rep.get("/reports/overview", headers=auth_header("BAN_HANG")).status_code == 403
    assert rep.get("/reports/overview", headers=auth_header("KE_TOAN")).status_code == 200
    assert rep.get("/reports/overview", headers=auth_header("QUAN_LY")).status_code == 200


def test_overview_counts_pending_approval_and_profit(world):
    body = world["rep"].get("/reports/overview", headers=auth_header("QUAN_LY")).json()
    assert body["pending_approval"] == 1
    assert body["revenue_shipped"] == 3600          # 3 × 1.200
    assert body["gross_profit_shipped"] == 600      # 3 × (1.200 - 1.000)


def test_abc_classifies_by_revenue(world):
    rows = world["rep"].get("/reports/abc", headers=auth_header("KE_TOAN")).json()
    assert [r["code"] for r in rows] == ["A1"]
    assert rows[0]["class"] == "A" and rows[0]["share_pct"] == 100.0


def test_supplier_performance_fill_rate(world):
    rows = world["rep"].get("/reports/supplier-performance", headers=auth_header("QUAN_LY")).json()
    row = rows[0]
    assert row["code"] == "NCC-R"
    assert row["fully_received_orders"] == 1
    # Đơn lớn 20.000 còn chờ duyệt nên không được tính vào tỷ lệ nhận đủ
    assert row["orders"] == 1
    assert row["fill_rate_pct"] == 100.0


def test_pipeline_lists_orders_waiting_for_action(world):
    body = world["rep"].get("/reports/pipeline", headers=auth_header("ADMIN")).json()
    assert len(body["purchase_pending_approval"]) == 1
    assert body["sales_waiting_ship"] == []
    assert body["sales_needing_reconciliation"] == []


def test_margin_by_customer_and_monthly_sales(world):
    margin = world["rep"].get("/reports/margin-by-customer", headers=auth_header("KE_TOAN")).json()
    assert margin[0]["code"] == "KH-R" and margin[0]["gross_profit"] == 600
    months = world["rep"].get("/reports/sales-by-month", headers=auth_header("KE_TOAN")).json()
    assert len(months) == 1 and months[0]["margin_pct"] == 16.7


def test_turnover_nets_out_compensated_issues(world):
    """Giao hàng thất bại rồi được bù trừ: lượng xuất trong báo cáo không tính phần đã hoàn lại."""
    # A1 đã giao 3 cái ở fixture. Đơn mới: 2 cái A1 (xuất được) rồi B1 đòi 999 (không đủ) -> bù trừ 2 cái A1
    so = world["sal"].post("/orders", json={"customer_id": world["customer"], "warehouse_id": world["wh"],
                                            "lines": [{"item_id": 1, "qty": 2}, {"item_id": 2, "qty": 999}]},
                           headers=auth_header("BAN_HANG")).json()
    world["sal"].post(f"/orders/{so['id']}/submit", headers=auth_header("BAN_HANG"))
    failed = world["sal"].post(f"/orders/{so['id']}/ship", headers=auth_header("THU_KHO", "thukho"))
    assert failed.status_code == 409

    turnover = world["rep"].get("/reports/turnover", params={"days": 30}, headers=auth_header("KE_TOAN")).json()
    row = [r for r in turnover["rows"] if r["code"] == "A1"][0]
    assert row["issued_in_period"] == 3  # chỉ 3 cái thực sự đã giao, 2 cái bù trừ không được tính
