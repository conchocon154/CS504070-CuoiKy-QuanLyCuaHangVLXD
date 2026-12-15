"""Quy trình nhập kho chuẩn: kiểm nghiệm, phiếu nhập, lô và hạn dùng, vị trí kệ, xuất theo FEFO."""

from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import inventory_service.main as inv
import purchasing_service.main as pur
from tests.conftest import auth_header

SOON = (date.today() + timedelta(days=20)).isoformat()
LATER = (date.today() + timedelta(days=200)).isoformat()
PAST = (date.today() - timedelta(days=1)).isoformat()

ITEMS = {
    1: {"id": 1, "code": "OC-M6", "name": "Ốc M6", "unit": "cái", "active": True, "unit_price": 1000.0, "track_lot": False},
    2: {"id": 2, "code": "XM-PCB40", "name": "Xi măng PCB40", "unit": "bao", "active": True, "unit_price": 90000.0, "track_lot": True},
}


# ---------- inventory: lô, hạn dùng, FEFO ----------

@pytest.fixture
def stock(monkeypatch):
    monkeypatch.setattr(inv, "fetch_item", lambda item_id: ITEMS[item_id])
    with TestClient(inv.app, headers=auth_header("THU_KHO")) as c:
        wh = c.post("/warehouses", json={"code": "KHO-LO", "name": "Kho lô"}).json()
        yield c, wh["id"]


def test_lot_tracked_item_needs_lot_and_expiry(stock):
    c, wh = stock
    r = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 5})
    assert r.status_code == 422 and "theo dõi lô" in r.json()["detail"]
    ok = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 5,
                                            "lot_no": "l2611a", "expiry_date": LATER, "bin": "a-01-02"})
    assert ok.status_code == 201
    assert ok.json()["lots"] == [{"lot_no": "L2611A", "bin": "A-01-02", "supplier_code": "", "received_date": date.today().isoformat(),
                                  "expiry_date": LATER, "qty": 5}]


def test_expired_lot_cannot_be_received_and_lot_has_one_expiry(stock):
    c, wh = stock
    r = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 1, "lot_no": "L1", "expiry_date": PAST})
    assert r.status_code == 422
    c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 1, "lot_no": "L1", "expiry_date": LATER})
    clash = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 1, "lot_no": "L1", "expiry_date": SOON})
    assert clash.status_code == 409


def test_issue_picks_earliest_expiry_first(stock):
    c, wh = stock
    c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 10, "lot_no": "MUON", "expiry_date": LATER})
    c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 4, "lot_no": "SOM", "expiry_date": SOON})
    out = c.post("/movements/issue", json={"warehouse_id": wh, "item_id": 2, "qty": 6}).json()
    assert [(l["lot_no"], l["qty"]) for l in out["lots"]] == [("SOM", 4), ("MUON", 2)]
    lots = c.get("/stock/lots", params={"item_id": 2}).json()
    assert [(l["lot_no"], l["qty"], l["status"]) for l in lots] == [("MUON", 8, "CON_HAN")]
    assert c.get("/stock", params={"item_id": 2}).json()[0]["qty"] == 8


def test_expired_stock_is_not_issued(stock):
    c, wh = stock
    c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 2, "qty": 3, "lot_no": "CU", "expiry_date": SOON})
    with inv.sqlite3.connect(inv.DB_PATH) as conn:   # giả lập lô đã quá hạn trong lúc nằm kho
        conn.execute("UPDATE stock_lots SET expiry_date = ? WHERE lot_no = 'CU'", (PAST,))
    r = c.post("/movements/issue", json={"warehouse_id": wh, "item_id": 2, "qty": 1})
    assert r.status_code == 409 and "hết hạn" in r.json()["detail"]
    assert c.get("/stock/lots", params={"expiring_within_days": 0}).json()[0]["status"] == "HET_HAN"


def test_items_without_lot_still_work_and_replay_returns_lots(stock):
    c, wh = stock
    h = {"Idempotency-Key": "K-1"}
    first = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 1, "qty": 7, "doc_no": "PN-2026-00009"}, headers=h).json()
    again = c.post("/movements/receive", json={"warehouse_id": wh, "item_id": 1, "qty": 7, "doc_no": "PN-2026-00009"}, headers=h).json()
    assert again["replayed"] and again["lots"] == first["lots"]
    assert c.get("/movements", params={"doc_no": "PN-2026-00009"}).json()[0]["qty"] == 7


# ---------- purchasing: kiểm nghiệm, phiếu nhập ----------

@pytest.fixture
def po(monkeypatch):
    def check_item(item_id):
        return ITEMS[item_id]

    sent = []
    monkeypatch.setattr(pur, "_check_item", check_item)
    monkeypatch.setattr(pur, "_item_info", check_item)
    monkeypatch.setattr(pur, "_check_warehouse", lambda wh_id: None)
    monkeypatch.setattr(pur, "_warehouse_label", lambda wh_id: "KHO-01 - Kho chính")
    monkeypatch.setattr(pur, "_post_receipt", lambda *a, **k: sent.append(k.get("details")))
    with TestClient(pur.app, headers=auth_header("MUA_HANG", "muahang")) as buyer:
        sup = buyer.post("/suppliers", json={"code": "NCC-KN", "name": "Công ty VLXD A"}).json()
        order = buyer.post("/orders", json={"supplier_id": sup["id"], "warehouse_id": 1, "lines": [
            {"item_id": 1, "qty": 100}, {"item_id": 2, "qty": 50}]}).json()
        buyer.post(f"/orders/{order['id']}/confirm")
    with TestClient(pur.app, headers=auth_header("THU_KHO", "thukho")) as wh:
        yield wh, order, sent


def test_inspection_splits_accepted_and_rejected(po):
    wh, order, sent = po
    l1, l2 = order["lines"]
    r = wh.post(f"/orders/{order['id']}/receive", json={"delivered_by": "Tài xế B", "lines": [
        {"line_id": l1["id"], "qty": 98, "qty_rejected": 2, "reject_reason": "Ren hỏng", "bin": "a-02-01"},
        {"line_id": l2["id"], "qty": 50, "lot_no": "L2611", "expiry_date": LATER, "bin": "b-01-01"},
    ]})
    assert r.status_code == 200
    after = r.json()
    assert after["status"] == "ORDERED"                       # còn thiếu 2 ốc, chờ giao bù
    assert [l["qty_received"] for l in after["lines"]] == [98, 50]

    insp = wh.get(f"/orders/{order['id']}/inspections").json()[0]
    assert insp["code"].startswith("KN-") and insp["receipt_no"].startswith("PN-")
    assert [(l["qty_delivered"], l["qty_accepted"], l["qty_rejected"]) for l in insp["lines"]] == [(100, 98, 2), (50, 50, 0)]
    assert sent[1] == {"doc_no": insp["receipt_no"], "lot_no": "L2611", "expiry_date": LATER, "bin": "B-01-01",
                       "supplier_code": "NCC-KN"}  # lô mang nguồn hàng

    note = wh.get(f"/receiving-notes/{insp['receipt_no']}").json()
    assert note["complete"] and note["total"] == 98 * 1000 + 50 * 90000
    assert [(l["qty_document"], l["qty"]) for l in note["lines"]] == [(100, 98), (50, 50)]
    html = wh.get(f"/receiving-notes/{insp['receipt_no']}/print").text
    assert "PHIẾU NHẬP KHO" in html and "01-VT" in html and "L2611" in html and "KHO-01" in html
    assert "BIÊN BẢN KIỂM NGHIỆM" in wh.get(f"/inspections/{insp['code']}/print").text


def test_rejected_qty_needs_reason_and_lot_item_needs_lot(po):
    wh, order, _ = po
    l1, l2 = order["lines"]
    no_reason = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": l1["id"], "qty": 1, "qty_rejected": 1}]})
    assert no_reason.status_code == 422
    no_lot = wh.post(f"/orders/{order['id']}/receive", json={"lines": [{"line_id": l2["id"], "qty": 5}]})
    assert no_lot.status_code == 422
    assert wh.get(f"/orders/{order['id']}/inspections").json() == []   # bị chặn trước khi lập biên bản


def test_all_rejected_makes_inspection_without_receipt(po):
    wh, order, sent = po
    l1 = order["lines"][0]
    r = wh.post(f"/orders/{order['id']}/receive", json={"lines": [
        {"line_id": l1["id"], "qty": 0, "qty_rejected": 100, "reject_reason": "Sai quy cách"}]})
    assert r.status_code == 200 and r.json()["lines"][0]["qty_received"] == 0
    insp = wh.get(f"/orders/{order['id']}/inspections").json()[0]
    assert insp["receipt_no"] == "" and sent == []
