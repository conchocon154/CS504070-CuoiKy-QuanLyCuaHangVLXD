"""Chạy lại hành trình mã hàng dùng trong bài thuyết trình và ghi kết quả ra file JSON.

CHỈ chạy trên bộ dữ liệu vừa seed (đơn PO-2026-00001 còn ORDERED): script nhận hàng và xuất 50 bao thật.
Ngày 02/12/2026 nhóm chạy trên một bộ dịch vụ tạm ở cổng 9200 với DB riêng, không động vào dữ liệu demo.

Chạy:  API_BASE=http://127.0.0.1:9200/api .venv/bin/python docs/tools/chay_hanh_trinh_ma_hang.py ket-qua.json
"""
import json
import os
import sys

import httpx

API = os.getenv("API_BASE", "http://127.0.0.1:9200/api")  # mặc định là bộ tạm, không phải demo 9100
OUT = sys.argv[1]
log = []


def login(u, p):
    r = httpx.post(f"{API}/auth/login", json={"username": u, "password": p})
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}


TK = login("thukho", "thukho123")
MH = login("muahang", "muahang123")


def call(step, method, path, who=TK, **kw):
    r = httpx.request(method, f"{API}{path}", headers=who, timeout=15, **kw)
    try:
        body = r.json()
    except Exception:
        body = r.text[:200]
    log.append({"step": step, "req": f"{method} /api{path}", "json": kw.get("json"), "status": r.status_code, "body": body})
    print(f"{r.status_code}  {step}")
    return r.status_code, body


# 1. Quy tắc mã khi tạo vật tư
call("tạo vật tư, mã gõ thường có khoảng trắng", "POST", "/catalog/items",
     json={"code": " xm-pcb50 ", "name": "Xi măng PCB50 (demo)", "unit": "bao", "track_lot": True, "unit_price": 105000})
call("mã có dấu, có khoảng trắng giữa", "POST", "/catalog/items", json={"code": "Xi măng 50", "name": "x", "unit": "bao"})
call("mã vạch sai chữ số kiểm tra", "POST", "/catalog/items", json={"code": "OC-M8", "name": "Ốc M8", "unit": "cái", "barcode": "2000000000016"})
call("trùng mã đã có", "POST", "/catalog/items", json={"code": "XM-PCB40", "name": "x", "unit": "bao"})
call("mã vạch đã gắn vật tư khác", "POST", "/catalog/items", json={"code": "OC-M8", "name": "Ốc M8", "unit": "cái", "barcode": "2000000000015"})
_, items = call("danh mục", "GET", "/catalog/items")
xm = next(i for i in items if i["code"] == "XM-PCB40")
body = {k: xm[k] for k in ("name", "unit", "category", "min_stock", "unit_price", "barcode", "track_lot")}
call("đổi mã vật tư", "PUT", f"/catalog/items/{xm['id']}", json={**body, "code": "XM-PCB40-MOI"})
call("tra theo mã vạch quét được", "GET", "/catalog/items/lookup/2000000000015")
call("tra theo mã gõ tay", "GET", "/catalog/items/lookup/xm-pcb40")

# 2. Đơn mua mẫu PO-2026-00001 (seed đã tạo, ORDERED)
_, orders = call("danh sách đơn mua", "GET", "/purchasing/orders?status=ORDERED")
po = next(o for o in orders if o["code"] == "PO-2026-00001")
line_xm = next(l for l in po["lines"] if l["item_id"] == xm["id"])
line_other = next(l for l in po["lines"] if l["item_id"] != xm["id"])
call("nhận xi măng không ghi lô", "POST", f"/purchasing/orders/{po['id']}/receive",
     json={"lines": [{"line_id": line_xm["id"], "qty": 50}]})
call("có hàng hỏng mà không ghi lý do", "POST", f"/purchasing/orders/{po['id']}/receive",
     json={"lines": [{"line_id": line_xm["id"], "qty": 48, "qty_rejected": 2, "lot_no": "L2612", "expiry_date": "2027-04-30"}]})
call("kiểm nghiệm và nhận hàng", "POST", f"/purchasing/orders/{po['id']}/receive",
     json={"delivered_by": "Tài xế NCC-01 (demo)", "note": "Giao lần 1",
           "lines": [{"line_id": line_xm["id"], "qty": 48, "qty_rejected": 2, "reject_reason": "Bao rách",
                      "lot_no": "l2612", "expiry_date": "2027-04-30", "bin": "b-02-01"},
                     {"line_id": line_other["id"], "qty": line_other["qty_ordered"], "bin": "C-01-02"}]})
_, insp = call("biên bản của đơn", "GET", f"/purchasing/orders/{po['id']}/inspections")
kn = insp[-1]["code"]
pn = insp[-1]["receipt_no"]
call("phiếu nhập kho", "GET", f"/purchasing/receiving-notes/{pn}")
call("chứng từ kho theo số phiếu", "GET", f"/inventory/movements?doc_no={pn}")
call("tồn theo lô của xi măng", "GET", f"/inventory/stock/lots?item_id={xm['id']}")
call("tồn tổng", "GET", f"/inventory/stock?item_id={xm['id']}")
call("đơn sau khi nhận", "GET", f"/purchasing/orders/{po['id']}")
call("biên bản kiểm nghiệm", "GET", f"/purchasing/inspections/{kn}")

# 3. Xuất 50 bao theo FEFO
wh = po["warehouse_id"]
r = httpx.post(f"{API}/inventory/movements/issue", headers={**TK, "Idempotency-Key": "DEMO-FEFO-1"},
               json={"warehouse_id": wh, "item_id": xm["id"], "qty": 50, "reference": "DEMO-FEFO", "note": "demo"})
log.append({"step": "xuất 50 bao (FEFO)", "req": "POST /api/inventory/movements/issue + Idempotency-Key DEMO-FEFO-1", "status": r.status_code, "body": r.json()})
print(r.status_code, "xuất FEFO")
r = httpx.post(f"{API}/inventory/movements/issue", headers={**TK, "Idempotency-Key": "DEMO-FEFO-1"},
               json={"warehouse_id": wh, "item_id": xm["id"], "qty": 50, "reference": "DEMO-FEFO", "note": "demo"})
log.append({"step": "gửi lại đúng khóa", "req": "POST /api/inventory/movements/issue + Idempotency-Key DEMO-FEFO-1", "status": r.status_code, "body": r.json()})
print(r.status_code, "gửi lại")
call("tồn theo lô sau khi xuất", "GET", f"/inventory/stock/lots?item_id={xm['id']}")
call("mua hàng thử nhập kho", "POST", "/inventory/movements/receive", who=MH,
     json={"warehouse_id": wh, "item_id": xm["id"], "qty": 1})

json.dump(log, open(OUT, "w"), ensure_ascii=False, indent=1)
