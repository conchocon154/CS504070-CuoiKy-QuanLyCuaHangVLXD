"""Reporting service: báo cáo và phân tích tổng hợp. Cổng 9106.

Service này KHÔNG có cơ sở dữ liệu riêng. Nó tổng hợp dữ liệu bằng cách gọi API của
catalog, inventory, purchasing, sales (API composition). Ưu điểm: không sao chép dữ liệu,
luôn đọc số liệu gốc. Nhược điểm: mỗi báo cáo tốn nhiều lệnh gọi, và nếu một service
ngừng thì báo cáo cần nó bị lỗi 503 (xem docs/02-phan-tich-chuyen-sau.md mục 6).

Mọi endpoint chỉ dành cho ADMIN, QUAN_LY, KE_TOAN (xem common/security.py, POLICY["reporting"]).
"""

import os
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from prometheus_fastapi_instrumentator import Instrumentator

from common.observability import install_request_id, trace_headers
from common.security import install_guard

CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:9101")
INVENTORY_URL = os.getenv("INVENTORY_URL", "http://127.0.0.1:9102")
PURCHASING_URL = os.getenv("PURCHASING_URL", "http://127.0.0.1:9103")
SALES_URL = os.getenv("SALES_URL", "http://127.0.0.1:9105")

app = FastAPI(title="Reporting Service", version="2.5.0")
install_guard(app, "reporting")
install_request_id(app, "reporting")
Instrumentator().instrument(app).expose(app)


def _get(base: str, path: str, params: dict | None = None):
    try:
        resp = httpx.get(f"{base}{path}", params=params, headers=trace_headers(), timeout=5.0)
    except httpx.HTTPError:
        raise HTTPException(503, f"Dịch vụ {base} không khả dụng, báo cáo chưa thể tạo")
    if resp.status_code >= 400:
        raise HTTPException(502, f"Dịch vụ trả về lỗi {resp.status_code} khi lấy {path}")
    return resp.json()


def _items() -> dict[int, dict]:
    return {i["id"]: i for i in _get(CATALOG_URL, "/items")}


def _warehouses() -> dict[int, dict]:
    return {w["id"]: w for w in _get(INVENTORY_URL, "/warehouses")}


def _shipped_orders() -> list[dict]:
    # đơn hoàn kho (giao không thành công) không tính doanh thu
    return [o for o in _get(SALES_URL, "/orders", {"status": "SHIPPED"}) if not o.get("returned")]


def _round(x: float, digits: int = 0) -> float:
    return round(x, digits)


@app.get("/health")
def health():
    return {"service": "reporting", "status": "UP"}


@app.get("/reports/overview")
def overview():
    items = _items()
    stock = _get(INVENTORY_URL, "/stock")
    stock_value = sum(s["qty"] * items[s["item_id"]]["unit_price"] for s in stock if s["item_id"] in items)
    purchase_orders = _get(PURCHASING_URL, "/orders")
    sales_orders = _get(SALES_URL, "/orders")
    shipped = [o for o in sales_orders if o["status"] == "SHIPPED" and not o.get("returned")]
    revenue = sum(l["qty_shipped"] * l["unit_price"] for o in shipped for l in o["lines"])
    cost = sum(l["qty_shipped"] * l["cost_price"] for o in shipped for l in o["lines"])
    status_counts = defaultdict(int)
    for o in sales_orders:
        status_counts[o["status"]] += 1
    po_counts = defaultdict(int)
    for o in purchase_orders:
        po_counts[o["status"]] += 1
    return {
        "items": len(items),
        "warehouses": len(_warehouses()),
        "stock_value": _round(stock_value),
        "revenue_shipped": _round(revenue),
        "gross_profit_shipped": _round(revenue - cost),
        "purchase_orders": dict(po_counts),
        "sales_orders": dict(status_counts),
        "pending_approval": po_counts.get("PENDING_APPROVAL", 0),
        "needs_reconciliation": sum(1 for o in sales_orders if o.get("needs_reconciliation")),
    }


@app.get("/reports/stock-value")
def stock_value():
    items = _items()
    totals: dict[int, float] = defaultdict(float)
    for s in _get(INVENTORY_URL, "/stock"):
        totals[s["item_id"]] += s["qty"]
    rows = []
    for item_id, qty in totals.items():
        item = items.get(item_id)
        if item is None:
            continue
        rows.append({
            "item_id": item_id,
            "code": item["code"],
            "name": item["name"],
            "qty": qty,
            "unit_cost": item["unit_price"],
            "value": _round(qty * item["unit_price"]),
        })
    rows.sort(key=lambda r: r["value"], reverse=True)
    return {"total_value": _round(sum(r["value"] for r in rows)), "rows": rows}


@app.get("/reports/low-stock")
def low_stock():
    return _get(INVENTORY_URL, "/stock/low")


@app.get("/reports/sales-by-month")
def sales_by_month():
    buckets: dict[str, dict] = defaultdict(lambda: {"orders": 0, "revenue": 0.0, "cost": 0.0})
    for o in _shipped_orders():
        month = (o.get("shipped_at") or o["created_at"])[:7]
        b = buckets[month]
        b["orders"] += 1
        for l in o["lines"]:
            b["revenue"] += l["qty_shipped"] * l["unit_price"]
            b["cost"] += l["qty_shipped"] * l["cost_price"]
    rows = []
    for month in sorted(buckets):
        b = buckets[month]
        profit = b["revenue"] - b["cost"]
        rows.append({
            "month": month,
            "orders": b["orders"],
            "revenue": _round(b["revenue"]),
            "cost": _round(b["cost"]),
            "gross_profit": _round(profit),
            "margin_pct": _round(100 * profit / b["revenue"], 1) if b["revenue"] else 0.0,
        })
    return rows


@app.get("/reports/abc")
def abc_analysis():
    """Phân loại vật tư theo doanh thu đã giao: A ~ 80% đầu, B ~ 15% tiếp, C ~ 5% cuối."""
    items = _items()
    revenue: dict[int, float] = defaultdict(float)
    qty: dict[int, float] = defaultdict(float)
    for o in _shipped_orders():
        for l in o["lines"]:
            revenue[l["item_id"]] += l["qty_shipped"] * l["unit_price"]
            qty[l["item_id"]] += l["qty_shipped"]
    total = sum(revenue.values())
    rows = []
    cumulative = 0.0
    for item_id, rev in sorted(revenue.items(), key=lambda kv: kv[1], reverse=True):
        share = rev / total if total else 0.0
        cumulative += share
        cls = "A" if cumulative - share < 0.80 else ("B" if cumulative - share < 0.95 else "C")
        rows.append({
            "item_id": item_id,
            "code": items.get(item_id, {}).get("code", "?"),
            "name": items.get(item_id, {}).get("name", "?"),
            "qty_shipped": qty[item_id],
            "revenue": _round(rev),
            "share_pct": _round(100 * share, 1),
            "cumulative_pct": _round(100 * cumulative, 1),
            "class": cls,
        })
    return rows


@app.get("/reports/margin-by-customer")
def margin_by_customer():
    customers = {c["id"]: c for c in _get(SALES_URL, "/customers")}
    agg: dict[int, dict] = defaultdict(lambda: {"orders": 0, "revenue": 0.0, "cost": 0.0})
    for o in _shipped_orders():
        a = agg[o["customer_id"]]
        a["orders"] += 1
        for l in o["lines"]:
            a["revenue"] += l["qty_shipped"] * l["unit_price"]
            a["cost"] += l["qty_shipped"] * l["cost_price"]
    rows = []
    for cid, a in agg.items():
        profit = a["revenue"] - a["cost"]
        rows.append({
            "customer_id": cid,
            "code": customers.get(cid, {}).get("code", "?"),
            "name": customers.get(cid, {}).get("name", "?"),
            "orders": a["orders"],
            "revenue": _round(a["revenue"]),
            "gross_profit": _round(profit),
            "margin_pct": _round(100 * profit / a["revenue"], 1) if a["revenue"] else 0.0,
        })
    rows.sort(key=lambda r: r["revenue"], reverse=True)
    return rows


@app.get("/reports/supplier-performance")
def supplier_performance():
    """Tỷ lệ nhận đủ và thời gian giao (từ lúc tạo đơn đến lúc nhận đủ) theo nhà cung cấp."""
    suppliers = {s["id"]: s for s in _get(PURCHASING_URL, "/suppliers")}
    agg: dict[int, dict] = defaultdict(lambda: {"orders": 0, "received_orders": 0, "ordered": 0.0, "received": 0.0,
                                                "lead_days": [], "value": 0.0})
    for o in _get(PURCHASING_URL, "/orders"):
        # Chỉ tính đơn đã được duyệt (ORDERED hoặc RECEIVED); đơn nháp, chờ duyệt, hủy, từ chối không tính
        if o["status"] not in ("ORDERED", "RECEIVED"):
            continue
        a = agg[o["supplier_id"]]
        a["orders"] += 1
        a["value"] += o["total"]
        for l in o["lines"]:
            a["ordered"] += l["qty_ordered"]
            a["received"] += l["qty_received"]
        if o["status"] == "RECEIVED" and o.get("received_at"):
            a["received_orders"] += 1
            created = datetime.fromisoformat(o["created_at"])
            done = datetime.fromisoformat(o["received_at"])
            a["lead_days"].append((done - created).total_seconds() / 86400)
    rows = []
    for sid, a in agg.items():
        lead = a["lead_days"]
        rows.append({
            "supplier_id": sid,
            "code": suppliers.get(sid, {}).get("code", "?"),
            "name": suppliers.get(sid, {}).get("name", "?"),
            "orders": a["orders"],
            "order_value": _round(a["value"]),
            "fill_rate_pct": _round(100 * a["received"] / a["ordered"], 1) if a["ordered"] else 0.0,
            "fully_received_orders": a["received_orders"],
            "avg_lead_days": _round(sum(lead) / len(lead), 2) if lead else None,
        })
    rows.sort(key=lambda r: r["order_value"], reverse=True)
    return rows


@app.get("/reports/turnover")
def turnover(days: int = Query(default=30, ge=1, le=365)):
    """Vòng quay tồn kho = lượng xuất trong kỳ / tồn hiện tại. Số ngày tồn = kỳ / vòng quay.

    Xuất đã bị bù trừ (phiếu -BU do Saga giao hàng tạo) được trừ ra khỏi lượng xuất.
    Xấp xỉ: dùng tồn hiện tại thay cho tồn bình quân, và chỉ đọc tối đa 500 chứng từ gần nhất
    (giới hạn của inventory-service). Xem docs/02-phan-tich-chuyen-sau.md mục 7.
    """
    items = _items()
    cutoff = datetime.now() - timedelta(days=days)
    out_qty: dict[int, float] = defaultdict(float)
    for m in _get(INVENTORY_URL, "/movements", {"limit": 500}):
        if datetime.fromisoformat(m["created_at"]) < cutoff:
            continue
        if m["direction"] == "OUT":
            out_qty[m["item_id"]] += m["qty"]
        elif m["reference"].endswith("-BU"):
            # Phiếu bù trừ của giao hàng thất bại: trừ ngược lại phần đã xuất nhầm trong kỳ
            out_qty[m["item_id"]] -= m["qty"]
    on_hand: dict[int, float] = defaultdict(float)
    for s in _get(INVENTORY_URL, "/stock"):
        on_hand[s["item_id"]] += s["qty"]
    rows = []
    for item_id in set(out_qty) | set(on_hand):
        if item_id not in items:
            continue
        issued = out_qty.get(item_id, 0.0)
        stock = on_hand.get(item_id, 0.0)
        turns = issued / stock if stock > 0 else None
        rows.append({
            "item_id": item_id,
            "code": items[item_id]["code"],
            "name": items[item_id]["name"],
            "issued_in_period": issued,
            "on_hand": stock,
            "turnover": _round(turns, 2) if turns is not None else None,
            "days_of_stock": _round(days / turns, 1) if turns else None,
        })
    rows.sort(key=lambda r: r["issued_in_period"], reverse=True)
    return {"period_days": days, "rows": rows}


@app.get("/reports/pipeline")
def pipeline():
    """Các đơn đang chờ xử lý: đơn mua chờ duyệt, đơn bán đã gửi nhưng chưa giao."""
    pos = _get(PURCHASING_URL, "/orders")
    sos = _get(SALES_URL, "/orders")
    return {
        "purchase_pending_approval": [
            {"id": o["id"], "code": o["code"], "total": o["total"], "created_by": o["created_by"]}
            for o in pos if o["status"] == "PENDING_APPROVAL"
        ],
        "purchase_open": [
            {"id": o["id"], "code": o["code"], "status": o["status"], "total": o["total"]}
            for o in pos if o["status"] == "ORDERED"
        ],
        "sales_waiting_ship": [
            {"id": o["id"], "code": o["code"], "customer_id": o["customer_id"], "total": o["total"]}
            for o in sos if o["status"] == "SUBMITTED"
        ],
        "sales_needing_reconciliation": [
            {"id": o["id"], "code": o["code"]} for o in sos if o.get("needs_reconciliation")
        ],
    }
