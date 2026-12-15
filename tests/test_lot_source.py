"""Nguồn hàng của từng lô (nhà cung cấp, ngày nhập) và khách chỉ định nguồn hàng khi mua."""

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import inventory_service.main as inv
from tests.conftest import auth_header
from tests.test_sales import _order, world  # noqa: F401

TODAY = date.today()
OLD = (TODAY - timedelta(days=10)).isoformat()
SOON = (TODAY + timedelta(days=30)).isoformat()
LATER = (TODAY + timedelta(days=300)).isoformat()
ITEM = {"id": 1, "code": "XM-1", "name": "Xi măng", "unit": "bao", "active": True, "track_lot": False, "unit_price": 1}


@pytest.fixture
def kho(monkeypatch):
    monkeypatch.setattr(inv, "fetch_item", lambda item_id: ITEM)
    with TestClient(inv.app, headers=auth_header("THU_KHO")) as c:
        wh = c.post("/warehouses", json={"code": "KHO-NG", "name": "Kho nguồn"}).json()["id"]
        rec = lambda **kw: c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 1, **kw})
        assert rec(qty=10, supplier_code="ncc-a", received_date=OLD, lot_no="A1", expiry_date=LATER).status_code == 201
        assert rec(qty=6, supplier_code="NCC-B", lot_no="B1", expiry_date=SOON).status_code == 201
        assert rec(qty=4, supplier_code="NCC-A", lot_no="A2", expiry_date=SOON).status_code == 201
        yield c, wh


def test_lots_keep_supplier_and_receipt_date(kho):
    c, wh = kho
    lots = c.get("/stock/lots", params={"warehouse_id": wh}).json()
    assert {(l["lot_no"], l["supplier_code"], l["received_date"]) for l in lots} == {
        ("A1", "NCC-A", OLD), ("B1", "NCC-B", TODAY.isoformat()), ("A2", "NCC-A", TODAY.isoformat())}
    only_a = c.get("/stock/lots", params={"supplier_code": "ncc-a"}).json()
    assert sum(l["qty"] for l in only_a) == 14
    assert [l["lot_no"] for l in c.get("/stock/lots", params={"received_date": OLD}).json()] == ["A1"]


def test_issue_from_chosen_supplier_still_fefo(kho):
    c, wh = kho
    out = c.post("/movements/issue", json={"warehouse_id": wh, "item_id": 1, "qty": 6, "supplier_code": "NCC-A"}).json()
    # trong hàng của NCC-A: lô A2 hạn gần lấy trước, rồi tới A1; không đụng lô B1 dù B1 cũng hạn gần
    assert [(p["lot_no"], p["qty"]) for p in out["lots"]] == [("A2", 4), ("A1", 2)]
    assert all(p["supplier_code"] == "NCC-A" for p in out["lots"])


def test_issue_from_chosen_receipt_date(kho):
    c, wh = kho
    out = c.post("/movements/issue", json={"warehouse_id": wh, "item_id": 1, "qty": 3, "received_date": OLD}).json()
    assert [(p["lot_no"], p["received_date"]) for p in out["lots"]] == [("A1", OLD)]


def test_not_enough_from_chosen_source_names_the_condition(kho):
    c, wh = kho
    r = c.post("/movements/issue", json={"warehouse_id": wh, "item_id": 1, "qty": 7, "supplier_code": "NCC-B"})
    assert r.status_code == 409 and "nhà cung cấp NCC-B" in r.json()["detail"] and "có 6" in r.json()["detail"]


def test_receipt_date_cannot_be_in_future(kho):
    c, wh = kho
    r = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 1, "qty": 1,
                                           "received_date": (TODAY + timedelta(days=1)).isoformat()})
    assert r.status_code == 422


def test_old_database_is_migrated(tmp_path, monkeypatch):
    db = tmp_path / "old_inventory.db"
    with sqlite3.connect(db) as conn:
        conn.executescript(
            """
            CREATE TABLE warehouses (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, location TEXT NOT NULL DEFAULT '');
            CREATE TABLE stock (warehouse_id INTEGER NOT NULL, item_id INTEGER NOT NULL, qty REAL NOT NULL DEFAULT 0, PRIMARY KEY (warehouse_id, item_id));
            CREATE TABLE stock_lots (warehouse_id INTEGER NOT NULL, item_id INTEGER NOT NULL, lot_no TEXT NOT NULL DEFAULT '',
                bin TEXT NOT NULL DEFAULT '', expiry_date TEXT, qty REAL NOT NULL DEFAULT 0,
                received_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')), PRIMARY KEY (warehouse_id, item_id, lot_no, bin));
            CREATE TABLE movement_lots (movement_id INTEGER NOT NULL, lot_no TEXT NOT NULL, bin TEXT NOT NULL, expiry_date TEXT, qty REAL NOT NULL);
            INSERT INTO warehouses (code, name) VALUES ('KHO-01', 'Kho');
            INSERT INTO stock VALUES (1, 1, 12);
            INSERT INTO stock_lots (warehouse_id, item_id, lot_no, bin, expiry_date, qty, received_at)
                VALUES (1, 1, 'DK-2026', 'A-01-01', '2027-01-31', 12, '2026-11-20 08:00:00');
            """
        )
    monkeypatch.setattr(inv, "DB_PATH", str(db))
    inv.init_db()
    inv.init_db()  # chạy lại không lỗi, không chép đôi
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT lot_no, bin, supplier_code, received_date, qty FROM stock_lots").fetchall()
        assert rows == [("DK-2026", "A-01-01", "", "2026-11-20", 12.0)]
        cols = [r[1] for r in conn.execute("PRAGMA table_info(movement_lots)")]
        assert "supplier_code" in cols and "received_date" in cols


def test_sales_line_with_chosen_supplier(world):
    inv_c, sal, wh = world["inv"], world["sal"], world["wh"]
    # vật tư 1 đã có 10 cái không nguồn; thêm 3 cái của NCC-X
    inv_c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 1, "qty": 3, "supplier_code": "NCC-X", "lot_no": "X1"},
               headers=auth_header("THU_KHO"))
    order = _order(world, [{"item_id": 1, "qty": 5, "supplier_code": "ncc-x"}])
    assert order["lines"][0]["req_supplier_code"] == "NCC-X"
    sub = sal.post(f"/orders/{order['id']}/submit", headers=auth_header("BAN_HANG")).json()
    assert sub["stock_warnings"] == [{"item_id": 1, "on_hand": 3, "qty_ordered": 5}]  # chỉ đếm hàng NCC-X
    r = sal.post(f"/orders/{order['id']}/ship", headers=auth_header("THU_KHO"))
    assert r.status_code == 409 and "nhà cung cấp NCC-X" in r.json()["detail"]

    ok = _order(world, [{"item_id": 1, "qty": 2, "supplier_code": "NCC-X"}])
    sal.post(f"/orders/{ok['id']}/submit", headers=auth_header("BAN_HANG"))
    shipped = sal.post(f"/orders/{ok['id']}/ship", headers=auth_header("THU_KHO")).json()
    assert [(x["lot_no"], x["supplier_code"], x["qty"]) for x in shipped["lines"][0]["lots"]] == [("X1", "NCC-X", 2)]
    note = sal.get(f"/orders/{ok['id']}/delivery-note/print").text
    assert "Khách chỉ định: NCC NCC-X" in note and "NCC NCC-X" in note
