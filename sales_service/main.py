"""Sales service: khách hàng và đơn bán hàng (đơn xuất). Cổng 9105.

Vòng đời đơn bán:
    DRAFT --submit--> SUBMITTED --ship (THU_KHO)--> SHIPPED
    DRAFT | SUBMITTED --cancel--> CANCELLED

Khác với đơn mua (nhận từng phần), giao hàng là ATOMIC ở mức nghiệp vụ:
- inventory-service được gọi xuất kho từng dòng, mỗi dòng được commit riêng;
- nếu một dòng thất bại, các dòng đã xuất được BÙ TRỪ bằng phiếu nhập ngược lại;
- nếu bù trừ cũng thất bại, đơn được đánh dấu needs_reconciliation = 1 để kiểm tra tay.
Đây là mẫu Saga điều phối (orchestration) với bù trừ, xem docs/02-phan-tich-chuyen-sau.md mục 5.

Mỗi lệnh xuất và lệnh bù trừ có Idempotency-Key riêng. Khi kho không phản hồi, sales tra cứu
chứng từ theo khóa (GET /movements/by-key) để biết lệnh đó đã được ghi hay chưa, thay vì đoán.

Giá bán mặc định = giá nhập tham chiếu trong catalog × (1 + SALES_MARKUP). Giá nhập được chụp lại
trong so_lines.cost_price lúc tạo đơn, để báo cáo lợi nhuận không đổi khi catalog đổi giá sau này.
"""

import os
import secrets
import sqlite3
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, Literal, Optional

import httpx
from html import escape

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, ConfigDict

from common.codes import MasterCode, OptionalCode, next_doc_number
from common.printing import money, money_words, page, qty, signatures
from common.observability import current_request_id, ensure_column, install_request_id, trace_headers
from common.security import AuthError, authorize, install_guard, SUPER_ROLE
from common.tax import REDUCED_TO, as_date, effective_rate, reduction_active, reduction_note, summarize

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("SALES_DB", str(ROOT / "data" / "sales.db"))
CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:9101")
INVENTORY_URL = os.getenv("INVENTORY_URL", "http://127.0.0.1:9102")
SHIPPING_URL = os.getenv("SHIPPING_URL", "http://127.0.0.1:9107")
# Bắt buộc soạn hàng có quét trước khi giao (đặt 0 chỉ để chạy các test cũ không đi qua bước soạn)
REQUIRE_PICKING = os.getenv("SALES_REQUIRE_PICKING", "1") != "0"
SALES_MARKUP = float(os.getenv("SALES_MARKUP", "0.2"))


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                phone TEXT NOT NULL DEFAULT '',
                address TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS sales_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                customer_id INTEGER NOT NULL,
                warehouse_id INTEGER NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('DRAFT', 'SUBMITTED', 'SHIPPED', 'CANCELLED')),
                note TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL DEFAULT '',
                shipped_by TEXT NOT NULL DEFAULT '',
                needs_reconciliation INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                shipped_at TEXT
            );
            CREATE TABLE IF NOT EXISTS so_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                qty_ordered REAL NOT NULL,
                qty_shipped REAL NOT NULL DEFAULT 0,
                unit_price REAL NOT NULL,
                cost_price REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS order_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                event TEXT NOT NULL,
                actor TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            """
        )
        ensure_column(conn, "order_events", "request_id", "TEXT NOT NULL DEFAULT ''")
        # Giao hàng và hóa đơn: số phiếu xuất kho kiêm giao hàng (PX-), số hóa đơn (HD-), người nhận, xác nhận đã giao
        for col in ("delivery_no", "invoice_no", "receiver_name", "receiver_phone", "delivery_address", "delivery_note", "received_by"):
            ensure_column(conn, "sales_orders", col, "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "sales_orders", "delivered_at", "TEXT")
        # Cách giao (SELF tự giao, SIM hãng vận chuyển mô phỏng, PICKUP khách tự lấy) và vận đơn bên shipping
        for col in ("ship_method", "tracking_no", "shipment_error"):
            ensure_column(conn, "sales_orders", col, "TEXT NOT NULL DEFAULT ''")
        # Chống giao nhầm: phiếu soạn (SH-), số kiện, mã nhận hàng 6 số, phiếu hoàn kho (HK-)
        for col in ("pick_no", "pick_status", "delivery_code", "return_no", "return_reason"):
            ensure_column(conn, "sales_orders", col, "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "sales_orders", "packages", "INTEGER NOT NULL DEFAULT 1")
        ensure_column(conn, "sales_orders", "delivery_code_fails", "INTEGER NOT NULL DEFAULT 0")
        ensure_column(conn, "sales_orders", "returned_at", "TEXT")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS so_picks (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, "
            "line_id INTEGER NOT NULL, item_id INTEGER NOT NULL, seq INTEGER NOT NULL, lot_no TEXT NOT NULL DEFAULT '', "
            "bin TEXT NOT NULL DEFAULT '', supplier_code TEXT NOT NULL DEFAULT '', received_date TEXT, expiry_date TEXT, "
            "qty REAL NOT NULL, picked_qty REAL NOT NULL DEFAULT 0, picked_by TEXT NOT NULL DEFAULT '', picked_at TEXT)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS so_line_lots (order_id INTEGER NOT NULL, line_id INTEGER NOT NULL, "
            "lot_no TEXT NOT NULL DEFAULT '', bin TEXT NOT NULL DEFAULT '', expiry_date TEXT, qty REAL NOT NULL)"
        )
        ensure_column(conn, "so_line_lots", "supplier_code", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "so_line_lots", "received_date", "TEXT")
        # Khách chỉ định nguồn hàng cho từng dòng: đúng lô, đúng nhà cung cấp, đúng ngày nhập lô
        for col in ("req_lot_no", "req_supplier_code"):
            ensure_column(conn, "so_lines", col, "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "so_lines", "req_received_date", "TEXT")
        # Thuế GTGT: chụp lại thuế suất gốc và cờ được giảm của vật tư lúc tạo đơn. Thuế suất áp dụng
        # tính theo ngày xuất kho (thời điểm lập hóa đơn), nên đơn đặt cuối 2026, giao đầu 2027 vẫn đúng 10%.
        ensure_column(conn, "so_lines", "vat_rate", "INTEGER NOT NULL DEFAULT 10")
        ensure_column(conn, "so_lines", "vat_reducible", "INTEGER NOT NULL DEFAULT 1")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Sales Service", version="2.5.0", lifespan=lifespan)
install_guard(app, "sales")
install_request_id(app, "sales")
Instrumentator().instrument(app).expose(app)


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def current_user(request: Request) -> str:
    try:
        return authorize(request.headers.get("authorization"))["sub"]
    except AuthError as e:
        raise HTTPException(e.status, e.detail)


class CustomerIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    code: MasterCode = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=300)


class ShipmentReq(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    method: Literal["SELF", "SIM", "PICKUP"] = "PICKUP"
    vehicle_code: str = Field(default="", max_length=30, description="Tự giao: mã xe")
    cod: bool = Field(default=False, description="Thu hộ tiền hàng khi giao")
    packages: int = Field(default=1, ge=1, le=999)


class ShipIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    """Thông tin giao hàng. Bỏ trống thì lấy theo khách hàng."""
    receiver_name: str = Field(default="", max_length=200)
    receiver_phone: str = Field(default="", max_length=30)
    delivery_address: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=300)
    method: Literal["SELF", "SIM", "PICKUP"] = Field(default="PICKUP", description="SELF tự giao, SIM gửi hãng (mô phỏng), PICKUP khách tự lấy")
    vehicle_code: str = Field(default="", max_length=30)
    cod: bool = False
    packages: int = Field(default=1, ge=1, le=999, description="Số kiện: mỗi kiện một nhãn có mã QR")


class ScanIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    code: str = Field(min_length=1, max_length=60, description="Mã vật tư hoặc mã vạch quét trên bao bì")
    lot_no: OptionalCode = Field(default="", max_length=50)
    qty: float = Field(default=1, gt=0)


class ReturnIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    reason: str = Field(default="", max_length=300)


class DeliverIn(BaseModel):
    delivery_code: str = Field(default="", max_length=10, description="Mã nhận hàng 6 số khách đọc khi nhận")
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    received_by: str = Field(min_length=1, max_length=200, description="Họ tên người nhận hàng")
    note: str = Field(default="", max_length=300)


class LineIn(BaseModel):
    item_id: int
    qty: float = Field(gt=0)
    unit_price: Optional[float] = Field(default=None, ge=0)
    lot_no: OptionalCode = Field(default="", max_length=50, description="Khách chỉ định số lô (bỏ trống: kho tự chọn FEFO)")
    supplier_code: OptionalCode = Field(default="", max_length=30, description="Khách chỉ định hàng của nhà cung cấp này")
    received_date: Optional[date] = Field(default=None, description="Khách chỉ định lô nhập ngày này")


class OrderIn(BaseModel):
    customer_id: int
    warehouse_id: int
    note: str = Field(default="", max_length=300)
    lines: list[LineIn] = Field(min_length=1)


# ---------- Gọi service khác ----------

def _catalog_item(item_id: int) -> dict:
    try:
        resp = httpx.get(f"{CATALOG_URL}/items/{item_id}", headers=trace_headers(), timeout=3.0)
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ danh mục vật tư không khả dụng")
    if resp.status_code == 404:
        raise HTTPException(404, f"Vật tư {item_id} không tồn tại")
    if resp.status_code >= 400:
        raise HTTPException(502, f"Catalog trả về lỗi {resp.status_code}")
    item = resp.json()
    if not item["active"]:
        raise HTTPException(422, f"Vật tư '{item['code']}' đã ngừng sử dụng")
    return item


def _check_warehouse(warehouse_id: int) -> None:
    try:
        resp = httpx.get(f"{INVENTORY_URL}/warehouses/{warehouse_id}", headers=trace_headers(), timeout=3.0)
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ kho không khả dụng")
    if resp.status_code == 404:
        raise HTTPException(404, f"Kho {warehouse_id} không tồn tại")
    if resp.status_code >= 400:
        raise HTTPException(502, f"Inventory trả về lỗi {resp.status_code}")


def _stock_on_hand(warehouse_id: int, item_id: int, line: Optional[dict] = None) -> float:
    """Tồn có thể giao. Dòng có chỉ định nguồn hàng thì chỉ đếm lô khớp, còn hạn."""
    line = line or {}
    constrained = line.get("req_lot_no") or line.get("req_supplier_code") or line.get("req_received_date")
    params = {"warehouse_id": warehouse_id, "item_id": item_id}
    if constrained:
        params.update({k: v for k, v in (("supplier_code", line.get("req_supplier_code")),
                                          ("received_date", line.get("req_received_date"))) if v})
    try:
        resp = httpx.get(f"{INVENTORY_URL}/stock/lots" if constrained else f"{INVENTORY_URL}/stock", params=params,
                         headers=trace_headers(), timeout=3.0)
        resp.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ kho không khả dụng")
    rows = resp.json()
    if constrained:
        rows = [r for r in rows if r["status"] != "HET_HAN" and (not line.get("req_lot_no") or r["lot_no"] == line["req_lot_no"])]
    return sum(r["qty"] for r in rows)


def _inventory_move(path: str, payload: dict, token: str | None, idem_key: str) -> tuple[str, str]:
    """Gọi xuất/nhập kho với token của người thao tác và khóa idempotent.

    Trả ("ok", "") nếu kho đã ghi; ("rejected", lý do) nếu kho từ chối (chắc chắn chưa ghi);
    ("unknown", lý do) nếu không kết nối được hoặc kho lỗi 5xx (chưa biết đã ghi hay chưa).
    """
    headers = trace_headers({"Idempotency-Key": idem_key})
    if token:
        headers["Authorization"] = token
    try:
        resp = httpx.post(f"{INVENTORY_URL}{path}", json=payload, headers=headers, timeout=5.0)
    except httpx.HTTPError:
        return "unknown", "Dịch vụ kho không phản hồi"
    if resp.status_code >= 400:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        return ("unknown" if resp.status_code >= 500 else "rejected"), str(detail)
    return "ok", ""


def _movement_applied(idem_key: str) -> bool | None:
    """Kho đã ghi chứng từ có khóa này chưa? None nếu không tra cứu được."""
    try:
        resp = httpx.get(f"{INVENTORY_URL}/movements/by-key/{idem_key}", headers=trace_headers(), timeout=3.0)
    except httpx.HTTPError:
        return None
    if resp.status_code == 200:
        return True
    if resp.status_code == 404:
        return False
    return None


def _settle(path: str, payload: dict, token: str | None, idem_key: str) -> tuple[str, str]:
    """Gọi kho; nếu kết quả không rõ thì tra cứu theo khóa để biết chắc."""
    result, error = _inventory_move(path, payload, token, idem_key)
    if result == "unknown":
        applied = _movement_applied(idem_key)
        if applied is True:
            return "ok", ""
        if applied is False:
            return "rejected", f"kho chưa ghi nhận ({error})"
    return result, error


# ---------- Helpers ----------

def _event(conn: sqlite3.Connection, order_id: int, event: str, actor: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO order_events (order_id, event, actor, detail, request_id) VALUES (?, ?, ?, ?, ?)",
        (order_id, event, actor, detail, current_request_id()),
    )


def _load_order(conn: sqlite3.Connection, order_id: int) -> dict:
    row = conn.execute("SELECT * FROM sales_orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Đơn bán không tồn tại")
    order = dict(row)
    lines = conn.execute("SELECT * FROM so_lines WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()
    order["lines"] = [dict(l) for l in lines]
    lots = conn.execute("SELECT * FROM so_line_lots WHERE order_id = ?", (order_id,)).fetchall()
    for l in order["lines"]:
        l["lots"] = [{"lot_no": x["lot_no"], "bin": x["bin"], "supplier_code": x["supplier_code"], "received_date": x["received_date"],
                      "expiry_date": x["expiry_date"], "qty": x["qty"]} for x in lots if x["line_id"] == l["id"]]
    order["delivered"] = bool(order.get("delivered_at"))
    order["returned"] = bool(order.get("returned_at"))
    order.pop("delivery_code", None)  # mã nhận hàng không trả qua API đơn: chỉ bán hàng xem riêng, in trên hóa đơn
    order["picks"] = [dict(r) | {"remaining": r["qty"] - r["picked_qty"]} for r in
                      conn.execute("SELECT * FROM so_picks WHERE order_id = ? ORDER BY bin, seq", (order_id,))]
    order["total"] = sum(l["qty_ordered"] * l["unit_price"] for l in order["lines"])  # chưa thuế
    order["gross_profit"] = sum(l["qty_shipped"] * (l["unit_price"] - l["cost_price"]) for l in order["lines"])
    # Ngày tính thuế: ngày xuất kho nếu đã xuất, chưa xuất thì tạm tính theo hôm nay
    tax_day = as_date(order["shipped_at"] if order["status"] == "SHIPPED" else None)
    for l in order["lines"]:
        l["vat_reducible"] = bool(l["vat_reducible"])
        l["vat_rate_applied"] = effective_rate(l["vat_rate"], l["vat_reducible"], tax_day)
    ordered = summarize((l["qty_ordered"] * l["unit_price"], l["vat_rate_applied"]) for l in order["lines"])
    shipped = summarize((l["qty_shipped"] * l["unit_price"], l["vat_rate_applied"]) for l in order["lines"])
    order["tax_date"] = tax_day.isoformat()
    order["vat"], order["total_payable"] = ordered["vat"], ordered["total"]
    order["shipped_subtotal"], order["shipped_vat"], order["shipped_payable"] = shipped["subtotal"], shipped["vat"], shipped["total"]
    return order


def _require_status(order: dict, *allowed: str, action: str) -> None:
    if order["status"] not in allowed:
        raise HTTPException(409, f"Không {action} được đơn ở trạng thái {order['status']}")


@app.get("/health")
def health():
    return {"service": "sales", "status": "UP"}


# ---------- Khách hàng ----------

@app.get("/customers")
def list_customers(conn: sqlite3.Connection = Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY code").fetchall()]


@app.post("/customers", status_code=201)
def create_customer(body: CustomerIn, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        cur = conn.execute(
            "INSERT INTO customers (code, name, phone, address) VALUES (?, ?, ?, ?)",
            (body.code, body.name, body.phone, body.address),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Mã khách hàng '{body.code}' đã tồn tại")
    return dict(conn.execute("SELECT * FROM customers WHERE id = ?", (cur.lastrowid,)).fetchone())


# ---------- Đơn bán ----------

@app.get("/orders")
def list_orders(status: Optional[str] = None, conn: sqlite3.Connection = Depends(get_conn)):
    sql = "SELECT id FROM sales_orders"
    params: list = []
    if status:
        sql += " WHERE status = ?"
        params.append(status)
    ids = [r["id"] for r in conn.execute(sql + " ORDER BY id DESC", params).fetchall()]
    return [_load_order(conn, i) for i in ids]


@app.get("/orders/{order_id}")
def get_order(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    return _load_order(conn, order_id)


@app.get("/orders/{order_id}/events")
def order_events(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _load_order(conn, order_id)
    return [dict(r) for r in conn.execute("SELECT * FROM order_events WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()]


@app.post("/orders", status_code=201)
def create_order(body: OrderIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    customer = conn.execute("SELECT id FROM customers WHERE id = ?", (body.customer_id,)).fetchone()
    if customer is None:
        raise HTTPException(404, "Khách hàng không tồn tại")
    _check_warehouse(body.warehouse_id)

    priced = []
    for line in body.lines:
        item = _catalog_item(line.item_id)
        cost = float(item["unit_price"])
        price = line.unit_price if line.unit_price is not None else round(cost * (1 + SALES_MARKUP), 0)
        priced.append((line, price, cost, int(item.get("vat_rate", 10)), int(bool(item.get("vat_reducible", True)))))

    cur = conn.execute(
        "INSERT INTO sales_orders (code, customer_id, warehouse_id, status, note, created_by) VALUES (?, ?, ?, 'DRAFT', ?, ?)",
        (next_doc_number(conn, "SO"), body.customer_id, body.warehouse_id, body.note, actor),
    )
    order_id = cur.lastrowid
    for line, price, cost, vat_rate, vat_reducible in priced:
        conn.execute(
            "INSERT INTO so_lines (order_id, item_id, qty_ordered, unit_price, cost_price, req_lot_no, req_supplier_code, req_received_date, "
            "vat_rate, vat_reducible) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (order_id, line.item_id, line.qty, price, cost, line.lot_no, line.supplier_code,
             line.received_date.isoformat() if line.received_date else None, vat_rate, vat_reducible),
        )
    _event(conn, order_id, "CREATED", actor)
    return _load_order(conn, order_id)


@app.post("/orders/{order_id}/submit")
def submit_order(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    order = _load_order(conn, order_id)
    _require_status(order, "DRAFT", action="gửi")
    # Chỉ cảnh báo, không giữ chỗ tồn kho (chưa có cơ chế đặt trước). Kiểm tra thật nằm ở bước giao hàng.
    warnings = []
    for line in order["lines"]:
        on_hand = _stock_on_hand(order["warehouse_id"], line["item_id"], line)
        if on_hand < line["qty_ordered"]:
            warnings.append({"item_id": line["item_id"], "on_hand": on_hand, "qty_ordered": line["qty_ordered"]})
    conn.execute("UPDATE sales_orders SET status = 'SUBMITTED' WHERE id = ?", (order_id,))
    _event(conn, order_id, "SUBMITTED", actor, f"{len(warnings)} dòng thiếu tồn tại thời điểm gửi")
    result = _load_order(conn, order_id)
    result["stock_warnings"] = warnings
    return result


@app.post("/orders/{order_id}/pick")
def plan_pick(order_id: int, request: Request, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Lập phiếu soạn hàng SH-<năm>-<số>: kho chọn lô theo FEFO và nguồn hàng khách chỉ định, chưa trừ tồn.
    Lập lại được khi chưa quét gì (ví dụ tồn vừa thay đổi)."""
    token = request.headers.get("authorization")
    order = _load_order(conn, order_id)
    _require_status(order, "SUBMITTED", action="soạn hàng cho")
    if any(p["picked_qty"] > 0 for p in order["picks"]):
        raise HTTPException(409, "Đang soạn dở: bấm Soạn lại từ đầu nếu muốn lập phương án mới")
    headers = trace_headers({"Authorization": token} if token else None)
    plans = []
    for n, line in enumerate(order["lines"], 1):
        body = {"warehouse_id": order["warehouse_id"], "item_id": line["item_id"], "qty": line["qty_ordered"],
                "lot_no": line["req_lot_no"], "supplier_code": line["req_supplier_code"], "received_date": line["req_received_date"]}
        try:
            resp = httpx.post(f"{INVENTORY_URL}/stock/plan", json=body, headers=headers, timeout=5.0)
        except httpx.HTTPError:
            raise HTTPException(503, "Dịch vụ kho không khả dụng")
        if resp.status_code >= 400:
            detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            raise HTTPException(resp.status_code if resp.status_code < 500 else 503, f"Dòng {n}: {detail}")
        plans.append((line, resp.json()["lots"]))
    conn.execute("DELETE FROM so_picks WHERE order_id = ?", (order_id,))
    for line, lots in plans:
        for seq, lot in enumerate(lots, 1):
            conn.execute("INSERT INTO so_picks (order_id, line_id, item_id, seq, lot_no, bin, supplier_code, received_date, expiry_date, qty) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (order_id, line["id"], line["item_id"], seq, lot["lot_no"], lot["bin"], lot.get("supplier_code", ""),
                          lot.get("received_date"), lot.get("expiry_date"), lot["qty"]))
    pick_no = order["pick_no"] or next_doc_number(conn, "SH")
    conn.execute("UPDATE sales_orders SET pick_no = ?, pick_status = 'PICKING' WHERE id = ?", (pick_no, order_id))
    _event(conn, order_id, "PICK_PLANNED", actor, f"phiếu soạn {pick_no}, {sum(len(l) for _, l in plans)} vị trí lấy hàng")
    return _load_order(conn, order_id)


@app.post("/orders/{order_id}/pick/scan")
def scan_pick(order_id: int, body: ScanIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Quét hàng khi lấy trên kệ: đúng mặt hàng, đúng lô, không lấy dư. Sai thì báo rõ phải lấy gì, ở kệ nào."""
    order = _load_order(conn, order_id)
    _require_status(order, "SUBMITTED", action="soạn hàng cho")
    if order["pick_status"] != "PICKING":
        raise HTTPException(409, "Chưa lập phiếu soạn" if not order["pick_status"] else "Đã soạn đủ hàng cho đơn này")
    try:
        resp = httpx.get(f"{CATALOG_URL}/items/lookup/{body.code}", headers=trace_headers(), timeout=3.0)
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ danh mục vật tư không khả dụng")
    if resp.status_code == 404:
        raise HTTPException(422, f"Không nhận ra mã '{body.code}': không phải mã vật tư hay mã vạch nào")
    item = resp.json()
    mine = [p for p in order["picks"] if p["item_id"] == item["id"]]
    if not mine:
        raise HTTPException(422, f"Lấy nhầm hàng: {item['code']} ({item['name']}) không có trong đơn {order['code']}")
    open_ = [p for p in mine if p["remaining"] > 0]
    if not open_:
        raise HTTPException(422, f"{item['code']} đã soạn đủ, không lấy thêm")
    match = [p for p in open_ if p["lot_no"] == body.lot_no]
    if not match:
        need = "; ".join(f"lô {p['lot_no'] or '(không lô)'} {('ở kệ ' + p['bin']) if p['bin'] else '(chưa ghi kệ)'} còn {p['remaining']:g}" for p in open_)
        raise HTTPException(422, f"Sai lô: quét lô {body.lot_no or '(không lô)'}, nhưng {item['code']} phải lấy {need}")
    left = sum(p["remaining"] for p in match)
    if body.qty > left:
        raise HTTPException(422, f"Lấy dư: {item['code']} lô {body.lot_no or '(không lô)'} chỉ còn phải lấy {left:g}, vừa quét {body.qty:g}")
    need, now = body.qty, datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for p in match:
        take = min(need, p["remaining"])
        if take > 0:
            conn.execute("UPDATE so_picks SET picked_qty = picked_qty + ?, picked_by = ?, picked_at = ? WHERE id = ?", (take, actor, now, p["id"]))
            need -= take
    done = conn.execute("SELECT COUNT(*) FROM so_picks WHERE order_id = ? AND picked_qty < qty", (order_id,)).fetchone()[0] == 0
    _event(conn, order_id, "PICK_SCAN", actor, f"{item['code']} lô {body.lot_no or '-'}: {body.qty:g}")
    if done:
        conn.execute("UPDATE sales_orders SET pick_status = 'PICKED' WHERE id = ?", (order_id,))
        _event(conn, order_id, "PICKED", actor, f"soạn đủ hàng theo phiếu {order['pick_no']}")
    return _load_order(conn, order_id)


@app.post("/orders/{order_id}/pick/reset")
def reset_pick(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Soạn lại từ đầu (ví dụ quét nhầm số lượng): xóa số đã quét, giữ phương án lấy hàng."""
    order = _load_order(conn, order_id)
    _require_status(order, "SUBMITTED", action="soạn lại")
    conn.execute("UPDATE so_picks SET picked_qty = 0, picked_by = '', picked_at = NULL WHERE order_id = ?", (order_id,))
    if order["pick_status"]:
        conn.execute("UPDATE sales_orders SET pick_status = 'PICKING' WHERE id = ?", (order_id,))
    _event(conn, order_id, "PICK_RESET", actor)
    return _load_order(conn, order_id)


def _receive_back(order: dict, lots: list[dict], qty_fallback: float, item_id: int, token: Optional[str], key: str,
                  reference: str, note: str, doc_no: str = "") -> tuple[str, str]:
    """Nhập lại đúng các lô đã xuất (bù trừ Saga, hoàn kho). Mỗi lô một khóa riêng nên gửi lại an toàn."""
    lots = lots or [{"lot_no": "", "bin": "", "supplier_code": "", "received_date": None, "expiry_date": None, "qty": qty_fallback}]
    for j, lot in enumerate(lots):
        result, error = "rejected", ""
        for _ in range(2):
            result, error = _settle("/movements/receive", {
                "warehouse_id": order["warehouse_id"], "item_id": item_id, "qty": lot["qty"], "reference": reference,
                "note": note, "doc_no": doc_no, "lot_no": lot.get("lot_no") or "", "bin": lot.get("bin") or "",
                "supplier_code": lot.get("supplier_code") or "", "received_date": lot.get("received_date"),
                "expiry_date": lot.get("expiry_date"),
            }, token, f"{key}-{j}")
            if result != "unknown":
                break
        if result != "ok":
            return result, error
    return "ok", ""


@app.post("/orders/{order_id}/ship")
def ship_order(order_id: int, request: Request, body: Optional[ShipIn] = None, actor: str = Depends(current_user),
               conn: sqlite3.Connection = Depends(get_conn)):
    """Giao hàng theo kiểu Saga: xuất đúng các lô đã soạn (mỗi vị trí lấy hàng một lệnh), lỗi thì nhập lại đúng lô đã xuất.

    Mỗi lượt giao có số phiếu xuất kho kiêm giao hàng PX-<năm>-<số>, ghi vào chứng từ kho.
    Giao thành công thì cấp số hóa đơn HD-<năm>-<số>, mã nhận hàng 6 số, lưu người nhận, số kiện, lô, kệ đã lấy.
    """
    token = request.headers.get("authorization")
    order = _load_order(conn, order_id)
    _require_status(order, "SUBMITTED", action="giao hàng")
    if REQUIRE_PICKING and order["pick_status"] != "PICKED":
        raise HTTPException(409, "Chưa soạn đủ hàng: lập phiếu soạn và quét từng vị trí lấy hàng trước khi giao")
    ship = body or ShipIn()
    if ship.method == "SELF":
        _check_vehicle(ship.vehicle_code)  # kiểm xe trước khi xuất kho: sai xe thì chưa có gì bị trừ
    attempt = uuid.uuid4().hex[:8]  # mỗi lần bấm giao hàng là một lượt Saga riêng
    delivery_no = next_doc_number(conn, "PX")
    conn.commit()  # giữ số phiếu đã cấp; lượt giao lỗi thì phiếu này ghi là không dùng

    # Việc xuất kho: theo phiếu soạn thì mỗi vị trí đã quét là một lệnh xuất đúng lô; không soạn thì mỗi dòng một lệnh FEFO
    if order["pick_status"] == "PICKED":
        tasks = [{"line_id": p["line_id"], "item_id": p["item_id"], "qty": p["picked_qty"],
                  "key": f"{order['code']}-{attempt}-L{p['line_id']}-P{p['seq']}",
                  "filters": {"lot_no": p["lot_no"], "bin": p["bin"], "supplier_code": p["supplier_code"], "received_date": p["received_date"]}}
                 for p in order["picks"] if p["picked_qty"] > 0]
    else:
        tasks = [{"line_id": l["id"], "item_id": l["item_id"], "qty": l["qty_ordered"], "key": f"{order['code']}-{attempt}-L{l['id']}",
                  "filters": {"lot_no": l["req_lot_no"], "supplier_code": l["req_supplier_code"], "received_date": l["req_received_date"]}}
                 for l in order["lines"]]

    issued: list[dict] = []
    for task in tasks:
        result, error = _settle("/movements/issue", {
            "warehouse_id": order["warehouse_id"], "item_id": task["item_id"], "qty": task["qty"],
            "reference": order["code"], "doc_no": delivery_no, "note": "Xuất bán", **task["filters"],
        }, token, task["key"])
        if result == "ok":
            issued.append(task)
            continue

        # Thất bại: nhập lại đúng các lô đã xuất trong lượt này (thử lại an toàn nhờ khóa riêng)
        failed_compensations = []
        for done in issued:
            comp_result, comp_error = _receive_back(order, _movement_lots_by_key(done["key"]), done["qty"], done["item_id"], token,
                                                    done["key"] + "-BU", order["code"] + "-BU", "Bù trừ do giao hàng thất bại")
            if comp_result != "ok":
                failed_compensations.append(f"vật tư {done['item_id']}: {comp_error}")
        unknown_line = result == "unknown"
        if failed_compensations or unknown_line:
            reasons = failed_compensations + ([f"không xác định được lệnh {task['key']}: {error}"] if unknown_line else [])
            conn.execute("UPDATE sales_orders SET needs_reconciliation = 1 WHERE id = ?", (order_id,))
            _event(conn, order_id, "COMPENSATION_FAILED", actor, "; ".join(reasons) + f"; phiếu {delivery_no} không dùng")
            conn.commit()
            raise HTTPException(500, f"Giao hàng thất bại và chưa hoàn tác chắc chắn, cần đối soát tay: {error}")
        hint = "; lô đã soạn không còn đủ, bấm Soạn lại" if order["pick_status"] == "PICKED" else ""
        _event(conn, order_id, "SHIP_ROLLED_BACK", actor, f"Lỗi ở vật tư {task['item_id']}: {error}; phiếu {delivery_no} không dùng")
        conn.commit()
        raise HTTPException(409, f"Giao hàng thất bại, đã hoàn tác {len(issued)} lệnh xuất: {error}{hint}")

    # Lô, kệ kho đã lấy: tra lại chứng từ theo khóa (đúng cả khi phản hồi từng bị mất)
    shipped_qty: dict[int, float] = {}
    for task in issued:
        shipped_qty[task["line_id"]] = shipped_qty.get(task["line_id"], 0) + task["qty"]
        for lot in _movement_lots_by_key(task["key"]):
            conn.execute("INSERT INTO so_line_lots (order_id, line_id, lot_no, bin, supplier_code, received_date, expiry_date, qty) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (order_id, task["line_id"], lot.get("lot_no", ""), lot.get("bin", ""), lot.get("supplier_code", ""),
                          lot.get("received_date"), lot.get("expiry_date"), lot["qty"]))
    for line_id, q in shipped_qty.items():
        conn.execute("UPDATE so_lines SET qty_shipped = ? WHERE id = ?", (q, line_id))
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (order["customer_id"],)).fetchone()
    conn.execute(
        "UPDATE sales_orders SET status = 'SHIPPED', shipped_by = ?, shipped_at = ?, delivery_no = ?, invoice_no = ?, "
        "receiver_name = ?, receiver_phone = ?, delivery_address = ?, delivery_note = ?, ship_method = ?, packages = ?, "
        "delivery_code = ? WHERE id = ?",
        (actor, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), delivery_no, next_doc_number(conn, "HD"),
         ship.receiver_name.strip() or (customer["name"] if customer else ""),
         ship.receiver_phone.strip() or (customer["phone"] if customer else ""),
         ship.delivery_address.strip() or (customer["address"] if customer else ""), ship.note.strip(), ship.method,
         ship.packages, f"{secrets.randbelow(10**6):06d}", order_id),
    )
    _event(conn, order_id, "SHIPPED", actor, f"{len(issued)} lệnh xuất, lượt {attempt}, phiếu {delivery_no}, {ship.packages} kiện")
    conn.commit()  # hàng đã ra khỏi kho: chốt đơn trước, rồi mới tạo vận đơn bên shipping
    if ship.method != "PICKUP":
        _create_shipment(conn, order_id, ShipmentReq(method=ship.method, vehicle_code=ship.vehicle_code, cod=ship.cod,
                                                     packages=ship.packages), token, actor)
    return _load_order(conn, order_id)


MAX_CODE_FAILS = 5


def _check_delivery_code(conn: sqlite3.Connection, order_id: int, given: str, actor: str) -> None:
    """So mã nhận hàng khách đọc với mã của đơn. Sai thì đếm, sai quá 5 lần thì khóa: bán hàng phải gọi lại khách."""
    row = conn.execute("SELECT delivery_code, delivery_code_fails FROM sales_orders WHERE id = ?", (order_id,)).fetchone()
    if not row["delivery_code"]:
        return  # đơn xuất trước bản 2.5, chưa có mã
    if row["delivery_code_fails"] >= MAX_CODE_FAILS:
        raise HTTPException(423, "Nhập sai mã nhận hàng quá 5 lần: bán hàng liên hệ khách xác minh rồi mở khóa")
    if not secrets.compare_digest((given or "").strip(), row["delivery_code"]):
        conn.execute("UPDATE sales_orders SET delivery_code_fails = delivery_code_fails + 1 WHERE id = ?", (order_id,))
        _event(conn, order_id, "DELIVERY_CODE_WRONG", actor, f"lần sai thứ {row['delivery_code_fails'] + 1}")
        conn.commit()
        raise HTTPException(422, "Sai mã nhận hàng: không giao. Hỏi lại khách mã 6 số in trên hóa đơn hoặc tin nhắn")


@app.post("/orders/{order_id}/delivery-code/check")
def check_delivery_code(order_id: int, body: DeliverIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Vận chuyển gọi trước khi báo giao thành công: đúng mã mới được giao."""
    order = _load_order(conn, order_id)
    _require_status(order, "SHIPPED", action="kiểm mã nhận hàng cho")
    _check_delivery_code(conn, order_id, body.delivery_code, actor)
    return {"ok": True}


@app.post("/orders/{order_id}/delivery-code/unlock")
def unlock_delivery_code(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Bán hàng mở khóa sau khi gọi khách xác minh."""
    _load_order(conn, order_id)
    conn.execute("UPDATE sales_orders SET delivery_code_fails = 0 WHERE id = ?", (order_id,))
    _event(conn, order_id, "DELIVERY_CODE_UNLOCKED", actor)
    return {"ok": True}


@app.get("/orders/{order_id}/delivery-code")
def get_delivery_code(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    """Mã nhận hàng để bán hàng báo khách (in trên hóa đơn). Thủ kho, tài xế không xem được (bảng POLICY)."""
    row = conn.execute("SELECT code, delivery_code FROM sales_orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Đơn bán không tồn tại")
    if not row["delivery_code"]:
        raise HTTPException(409, "Đơn chưa xuất kho nên chưa có mã nhận hàng")
    return {"order_code": row["code"], "delivery_code": row["delivery_code"]}


@app.post("/orders/{order_id}/return")
def return_to_stock(order_id: int, body: ReturnIn, request: Request, actor: str = Depends(current_user),
                    conn: sqlite3.Connection = Depends(get_conn)):
    """Hoàn kho khi giao không thành công: nhập lại đúng lô, kệ, nhà cung cấp, ngày nhập đã xuất, phiếu HK-<năm>-<số>.
    Gọi lại được: mỗi lô một khóa idempotent nên không nhập trùng. Đơn hoàn không tính doanh thu."""
    token = request.headers.get("authorization")
    order = _load_order(conn, order_id)
    _require_status(order, "SHIPPED", action="hoàn kho")
    if order["returned"]:
        return order
    if order["delivered"]:
        raise HTTPException(409, f"Đơn {order['code']} đã giao xong, không hoàn kho theo cách này")
    if order["tracking_no"] and not actor.startswith("svc-"):
        raise HTTPException(409, f"Đơn có vận đơn {order['tracking_no']}: báo Hoàn về kho trên vận đơn, kho tự nhập lại")
    return_no = order["return_no"] or next_doc_number(conn, "HK")
    conn.execute("UPDATE sales_orders SET return_no = ? WHERE id = ?", (return_no, order_id))
    conn.commit()
    for line in order["lines"]:
        result, error = _receive_back(order, line["lots"], line["qty_shipped"], line["item_id"], token,
                                      f"{order['code']}-HK-L{line['id']}", order["code"] + "-HK", "Hoàn kho: " + (body.reason or "giao không thành công"),
                                      return_no)
        if result != "ok":
            _event(conn, order_id, "RETURN_PENDING", actor, f"{return_no}: {error}")
            conn.commit()
            raise HTTPException(503 if result == "unknown" else 409, f"Chưa hoàn kho xong ({error}), gọi lại sau: không nhập trùng")
    conn.execute("UPDATE so_lines SET qty_shipped = 0 WHERE order_id = ?", (order_id,))
    conn.execute("UPDATE sales_orders SET returned_at = ?, return_reason = ? WHERE id = ?",
                 (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), body.reason, order_id))
    _event(conn, order_id, "RETURNED", actor, f"phiếu hoàn kho {return_no}" + (f": {body.reason}" if body.reason else ""))
    return _load_order(conn, order_id)


def _check_vehicle(vehicle_code: str) -> None:
    if not vehicle_code:
        raise HTTPException(422, "Tự giao: chọn xe")
    try:
        resp = httpx.get(f"{SHIPPING_URL}/vehicles", headers=trace_headers(), timeout=3.0)
        resp.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ vận chuyển không khả dụng, chưa xuất kho")
    if vehicle_code.strip().upper() not in {v["code"] for v in resp.json()}:
        raise HTTPException(422, f"Không có xe '{vehicle_code}'")


def _create_shipment(conn: sqlite3.Connection, order_id: int, req: ShipmentReq, token: Optional[str], actor: str) -> None:
    """Tạo vận đơn bên shipping. Lỗi thì đơn vẫn là đã xuất kho, ghi lỗi để bấm Tạo vận đơn lại."""
    order = _load_order(conn, order_id)
    headers = trace_headers({"Authorization": token} if token else None)
    body = {"order_id": order_id, "order_code": order["code"], "method": req.method, "vehicle_code": req.vehicle_code,
            "packages": req.packages,
            "receiver_name": order["receiver_name"], "receiver_phone": order["receiver_phone"],
            "address": order["delivery_address"], "note": order["delivery_note"],
            "cod_amount": order["shipped_payable"] if req.cod else 0}  # thu hộ tổng thanh toán, đã gồm thuế GTGT
    try:
        resp = httpx.post(f"{SHIPPING_URL}/shipments", json=body, headers=headers, timeout=5.0)
        error = "" if resp.status_code < 400 else str(resp.json().get("detail", resp.text))
    except httpx.HTTPError:
        resp, error = None, "Dịch vụ vận chuyển không phản hồi"
    if error:
        conn.execute("UPDATE sales_orders SET shipment_error = ? WHERE id = ?", (error, order_id))
        _event(conn, order_id, "SHIPMENT_PENDING", actor, error)
    else:
        sh = resp.json()
        conn.execute("UPDATE sales_orders SET tracking_no = ?, ship_method = ?, shipment_error = '' WHERE id = ?",
                     (sh["tracking_no"], req.method, order_id))
        _event(conn, order_id, "SHIPMENT_CREATED", actor, f"{sh['carrier']} · vận đơn {sh['tracking_no']}")
    conn.commit()


@app.post("/orders/{order_id}/shipment")
def create_shipment_again(order_id: int, body: ShipmentReq, request: Request, actor: str = Depends(current_user),
                          conn: sqlite3.Connection = Depends(get_conn)):
    """Tạo (lại) vận đơn cho đơn đã xuất kho mà chưa có vận đơn, ví dụ lúc giao dịch vụ vận chuyển bị lỗi."""
    order = _load_order(conn, order_id)
    _require_status(order, "SHIPPED", action="tạo vận đơn cho")
    if order["returned"]:
        raise HTTPException(409, f"Đơn {order['code']} đã hoàn kho, không tạo vận đơn")
    if order["tracking_no"]:
        raise HTTPException(409, f"Đơn {order['code']} đã có vận đơn {order['tracking_no']}")
    if body.method == "PICKUP":
        raise HTTPException(422, "Khách tự lấy thì không cần vận đơn")
    if body.method == "SELF":
        _check_vehicle(body.vehicle_code)
    _create_shipment(conn, order_id, body, request.headers.get("authorization"), actor)
    result = _load_order(conn, order_id)
    if result["shipment_error"]:
        raise HTTPException(502, result["shipment_error"])
    return result


def _movement_lots_by_key(idem_key: str) -> list[dict]:
    try:
        resp = httpx.get(f"{INVENTORY_URL}/movements/by-key/{idem_key}", headers=trace_headers(), timeout=3.0)
    except httpx.HTTPError:
        return []
    return resp.json().get("lots", []) if resp.status_code == 200 else []


@app.post("/orders/{order_id}/deliver")
def confirm_delivery(order_id: int, body: DeliverIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Xác nhận khách đã nhận hàng (sau khi xuất kho). Ghi người nhận và thời điểm, không đổi doanh thu."""
    order = _load_order(conn, order_id)
    _require_status(order, "SHIPPED", action="xác nhận giao")
    if order["delivered"]:
        raise HTTPException(409, f"Đơn {order['code']} đã xác nhận giao lúc {order['delivered_at']}")
    if order["returned"]:
        raise HTTPException(409, f"Đơn {order['code']} đã hoàn kho, không xác nhận giao được")
    if not actor.startswith("svc-"):
        # người bấm tay: đơn có vận đơn thì xác nhận bên vận chuyển; khách tự lấy thì phải đọc đúng mã nhận hàng
        if order["tracking_no"]:
            raise HTTPException(409, f"Đơn có vận đơn {order['tracking_no']}: xác nhận giao ở màn hình vận đơn")
        _check_delivery_code(conn, order_id, body.delivery_code, actor)
    conn.execute("UPDATE sales_orders SET delivered_at = ?, received_by = ? WHERE id = ?",
                 (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), body.received_by.strip(), order_id))
    _event(conn, order_id, "DELIVERED", actor, f"người nhận {body.received_by.strip()}" + (f"; {body.note}" if body.note else ""))
    return _load_order(conn, order_id)


# ---------- In chứng từ ----------

def _item_info(item_id: int) -> dict:
    try:
        resp = httpx.get(f"{CATALOG_URL}/items/{item_id}", headers=trace_headers(), timeout=3.0)
        if resp.status_code == 200:
            return resp.json()
    except httpx.HTTPError:
        pass
    return {"code": f"#{item_id}", "name": f"Vật tư {item_id}", "unit": ""}


def _warehouse_label(warehouse_id: int) -> str:
    try:
        resp = httpx.get(f"{INVENTORY_URL}/warehouses/{warehouse_id}", headers=trace_headers(), timeout=3.0)
        if resp.status_code == 200:
            w = resp.json()
            return f"{w['code']} - {w['name']}"
    except httpx.HTTPError:
        pass
    return f"mã kho {warehouse_id}"


def _shipped_order(conn: sqlite3.Connection, order_id: int) -> tuple[dict, Optional[sqlite3.Row]]:
    order = _load_order(conn, order_id)
    if order["status"] != "SHIPPED":
        raise HTTPException(409, f"Đơn {order['code']} chưa xuất kho, chưa có phiếu giao và hóa đơn")
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (order["customer_id"],)).fetchone()
    return order, customer


@app.get("/orders/{order_id}/pick-list/print", response_class=HTMLResponse)
def print_pick_list(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    """Phiếu soạn hàng cho người lấy hàng: xếp theo kệ để đi một vòng, mỗi dòng ghi rõ lô phải lấy, ô tích khi lấy xong."""
    order = _load_order(conn, order_id)
    if not order["picks"]:
        raise HTTPException(409, f"Đơn {order['code']} chưa lập phiếu soạn")
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (order["customer_id"],)).fetchone()
    rows = ""
    for i, p in enumerate(order["picks"], 1):
        it = _item_info(p["item_id"])
        src = " · ".join(x for x in (f"NCC {p['supplier_code']}" if p["supplier_code"] else "",
                                      f"nhập {p['received_date']}" if p["received_date"] else "",
                                      f"HSD {p['expiry_date']}" if p["expiry_date"] else "") if x)
        rows += (f"<tr><td>{i}</td><td><b>{escape(p['bin'] or '—')}</b></td><td>{escape(it['code'])}<br>{escape(it['name'])}</td>"
                 f"<td><b>{escape(p['lot_no'] or 'không lô')}</b><br><small>{escape(src)}</small></td><td>{escape(it.get('unit', ''))}</td>"
                 f"<td class=n>{qty(p['qty'])}</td><td class=n>{qty(p['picked_qty']) if p['picked_qty'] else ''}</td><td>&#9744;</td></tr>")
    body = f"""<div class="top"><div><b>Bộ phận:</b> Kho<br>Kho: {escape(_warehouse_label(order['warehouse_id']))}</div>
<div style="text-align:right">Số: <b>{escape(order['pick_no'])}</b><br>Đơn bán {escape(order['code'])}</div></div>
<h1>PHIẾU SOẠN HÀNG</h1><p class="sub">Khách: {escape(customer['name'] if customer else '')} · xếp theo kệ, lấy đúng lô ghi trên phiếu</p>
<table><tr><th>STT</th><th>Kệ</th><th>Vật tư</th><th>Lô phải lấy</th><th>ĐVT</th><th>Số lượng</th><th>Đã quét</th><th>Lấy</th></tr>{rows}</table>
{signatures("Người soạn hàng", "Thủ kho")}
<p class="note">Lấy hàng xong phải quét mã vật tư và nhập số lô trên màn hình Soạn hàng; hệ thống chặn hàng lạ, sai lô, lấy dư.
Chưa quét đủ thì không xuất kho được.</p>"""
    return HTMLResponse(page(f"Phiếu soạn {order['pick_no']}", body))


@app.get("/orders/{order_id}/delivery-note/print", response_class=HTMLResponse)
def print_delivery_note(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    """Phiếu xuất kho kiêm giao hàng: số lượng, lô, kệ đã lấy, người nhận; không ghi giá."""
    order, customer = _shipped_order(conn, order_id)
    rows = ""
    for i, l in enumerate(order["lines"], 1):
        it = _item_info(l["item_id"])
        lots = "; ".join(f"{('lô ' + x['lot_no']) if x['lot_no'] else 'không lô'}{(' · kệ ' + x['bin']) if x['bin'] else ''}"
                         f"{(' · NCC ' + x['supplier_code']) if x['supplier_code'] else ''}"
                         f"{(' · nhập ' + x['received_date']) if x['received_date'] else ''}: {qty(x['qty'])}"
                         for x in l["lots"]) or "—"
        req = ", ".join(x for x in (f"lô {l['req_lot_no']}" if l["req_lot_no"] else "", f"NCC {l['req_supplier_code']}" if l["req_supplier_code"] else "",
                                    f"lô nhập ngày {l['req_received_date']}" if l["req_received_date"] else "") if x)
        rows += (f"<tr><td>{i}</td><td>{escape(it['name'])}{('<br><i>Khách chỉ định: ' + escape(req) + '</i>') if req else ''}</td>"
                 f"<td>{escape(it['code'])}</td><td>{escape(it.get('unit', ''))}</td>"
                 f"<td class=n>{qty(l['qty_ordered'])}</td><td class=n>{qty(l['qty_shipped'])}</td><td>{escape(lots)}</td></tr>")
    done = (f"<div class=box>Đã giao ngày {escape(order['delivered_at'][:16])}, người nhận: <b>{escape(order['received_by'])}</b></div>"
            if order["delivered"] else "")
    body = f"""<div class="top"><div><b>Đơn vị:</b> ....................<br><b>Bộ phận:</b> Kho</div>
<div style="text-align:right"><b>Mẫu số 02-VT</b><br>(tham khảo Phụ lục I, TT 99/2025/TT-BTC)</div></div>
<h1>PHIẾU XUẤT KHO KIÊM GIAO HÀNG</h1><p class="sub">Ngày {escape((order['shipped_at'] or '')[:10])} · Số: <b>{escape(order['delivery_no'])}</b></p>
<p>Khách hàng: <b>{escape(customer['name'] if customer else '')}</b> ({escape(customer['code'] if customer else '')})<br>
Người nhận: {escape(order['receiver_name'])} · Điện thoại: {escape(order['receiver_phone'] or '—')}<br>
Địa chỉ giao: {escape(order['delivery_address'] or '—')}<br>
Theo đơn bán số <b>{escape(order['code'])}</b>; hóa đơn số {escape(order['invoice_no'])}<br>
Xuất tại kho: {escape(_warehouse_label(order['warehouse_id']))}{('; theo phiếu soạn ' + escape(order['pick_no'])) if order['pick_no'] else ''}<br>Số kiện: {order['packages'] or 1}{('; vận đơn ' + escape(order['tracking_no'])) if order['tracking_no'] else ''}{('<br>Ghi chú: ' + escape(order['delivery_note'])) if order['delivery_note'] else ''}</p>
<table><tr><th>STT</th><th>Tên vật tư, quy cách</th><th>Mã số</th><th>ĐVT</th><th>Số lượng yêu cầu</th><th>Thực xuất</th><th>Lấy từ lô, kệ</th></tr>{rows}</table>
{done}{signatures("Người lập phiếu", "Thủ kho", "Người giao hàng", "Người nhận hàng")}
<p class="note">{"Lô, kệ đúng như đã quét khi soạn hàng (kho lập phiếu soạn theo hạn dùng gần nhất trước, FEFO)" if order["pick_no"] else "Lô, kệ do kho tự chọn theo hạn dùng gần nhất trước (FEFO)"}. Người nhận kiểm đếm đủ số kiện, ký nhận khi giao.</p>"""
    return HTMLResponse(page(f"Phiếu giao hàng {order['delivery_no']}", body))


def _vat_rows(order: dict, field: str, label_cols: int) -> tuple[str, float]:
    """Dòng tổng cộng chia theo thuế suất: cộng tiền hàng, tiền thuế GTGT, tổng thanh toán. field: qty_ordered | qty_shipped."""
    s = summarize((l[field] * l["unit_price"], l["vat_rate_applied"]) for l in order["lines"])
    pad = f"<td></td><td colspan={label_cols}>"
    html = ""
    for g in s["by_rate"]:
        html += (f"<tr>{pad}Cộng tiền hàng chịu thuế suất {g['rate']}%</td><td class=n>{money(g['amount'])}</td></tr>"
                 f"<tr>{pad}Tiền thuế GTGT {g['rate']}%</td><td class=n>{money(g['vat'])}</td></tr>")
    html += (f"<tr>{pad}<b>Cộng tiền hàng (chưa thuế)</b></td><td class=n><b>{money(s['subtotal'])}</b></td></tr>"
             f"<tr>{pad}<b>Tổng tiền thuế GTGT</b></td><td class=n><b>{money(s['vat'])}</b></td></tr>"
             f"<tr>{pad}<b>TỔNG TIỀN THANH TOÁN</b></td><td class=n><b>{money(s['total'])}</b></td></tr>")
    return html, s["total"]


def _vat_note(order: dict) -> str:
    note = reduction_note((l["vat_rate_applied"] for l in order["lines"]), as_date(order["tax_date"]))
    return f'<p class="note" style="margin-top:6px">{escape(note)}</p>' if note else ""


@app.get("/orders/{order_id}/invoice/print", response_class=HTMLResponse)
def print_invoice(order_id: int, request: Request, conn: sqlite3.Connection = Depends(get_conn)):
    """Hóa đơn bán hàng (bản in nội bộ): số lượng, đơn giá, thành tiền, số tiền bằng chữ."""
    order, customer = _shipped_order(conn, order_id)
    rows = ""
    for i, l in enumerate(order["lines"], 1):
        it = _item_info(l["item_id"])
        amount = l["qty_shipped"] * l["unit_price"]
        rows += (f"<tr><td>{i}</td><td>{escape(it['name'])} ({escape(it['code'])})</td><td>{escape(it.get('unit', ''))}</td>"
                 f"<td class=n>{qty(l['qty_shipped'])}</td><td class=n>{money(l['unit_price'])}</td>"
                 f"<td class=n>{l['vat_rate_applied']}%</td><td class=n>{money(amount)}</td></tr>")
    totals, total = _vat_rows(order, "qty_shipped", 5)
    code_box = ""
    try:
        role = authorize(request.headers.get("authorization")).get("role")
    except AuthError:
        role = None
    code_row = conn.execute("SELECT delivery_code, returned_at FROM sales_orders WHERE id = ?", (order_id,)).fetchone()
    if role in ("BAN_HANG", SUPER_ROLE) and code_row["delivery_code"] and not order["delivered"] and not code_row["returned_at"]:
        code_box = (f'<p style="border:2px dashed #000;padding:8px;text-align:center">Mã nhận hàng: '
                    f'<b style="font-size:22px;letter-spacing:6px">{code_row["delivery_code"]}</b><br>'
                    f'<i>Chỉ đọc mã này cho người giao hàng khi đã nhận đủ hàng</i></p>')
    body = f"""<div class="top"><div><b>Đơn vị bán hàng:</b> Cửa hàng vật liệu xây dựng (demo)<br><b>Địa chỉ:</b> ....................</div>
<div style="text-align:right">Số: <b>{escape(order['invoice_no'])}</b><br>Ngày {escape((order['shipped_at'] or '')[:10])}</div></div>
<h1>HÓA ĐƠN BÁN HÀNG</h1><p class="sub"><i>Bản in nội bộ</i></p>
<p>Người mua: <b>{escape(customer['name'] if customer else '')}</b> (mã khách {escape(customer['code'] if customer else '')})<br>
Địa chỉ: {escape((customer['address'] if customer else '') or order['delivery_address'] or '—')} · Điện thoại: {escape((customer['phone'] if customer else '') or '—')}<br>
Theo đơn bán số <b>{escape(order['code'])}</b>; phiếu xuất kho kiêm giao hàng số {escape(order['delivery_no'])}</p>
<table><tr><th>STT</th><th>Tên hàng hóa</th><th>ĐVT</th><th>Số lượng</th><th>Đơn giá (chưa thuế)</th><th>Thuế suất GTGT</th><th>Thành tiền (chưa thuế)</th></tr>{rows}
{totals}</table>
<p>Số tiền viết bằng chữ: <b><i>{escape(money_words(total))}</i></b></p>{_vat_note(order)}
{code_box}{signatures("Người mua hàng", "Người bán hàng")}
<p class="note">Chứng từ nội bộ để đối chiếu mua bán, giao nhận. Không thay thế hóa đơn điện tử theo Nghị định 123/2020/NĐ-CP
(sửa đổi bởi Nghị định 70/2025/NĐ-CP); hóa đơn GTGT hợp lệ phải lập trên hệ thống hóa đơn điện tử.</p>"""
    return HTMLResponse(page(f"Hóa đơn {order['invoice_no']}", body))


STATUS_VI = {"DRAFT": "Nháp, chưa gửi kho", "SUBMITTED": "Đã gửi kho, chờ soạn và xuất",
             "SHIPPED": "Đã xuất kho", "CANCELLED": "Đã hủy"}


@app.get("/orders/{order_id}/print", response_class=HTMLResponse)
def print_order(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    """Đơn đặt hàng in ngay khi khách đặt (mọi trạng thái): hàng, số lượng đặt, đơn giá, tạm tính, chỉ định nguồn hàng.
    Đưa khách ký xác nhận; số tiền thanh toán chốt trên hóa đơn theo số lượng thực giao."""
    order = _load_order(conn, order_id)
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (order["customer_id"],)).fetchone()
    rows = ""
    for i, l in enumerate(order["lines"], 1):
        it = _item_info(l["item_id"])
        req = ", ".join(x for x in (f"lô {l['req_lot_no']}" if l["req_lot_no"] else "", f"NCC {l['req_supplier_code']}" if l["req_supplier_code"] else "",
                                    f"lô nhập ngày {l['req_received_date']}" if l["req_received_date"] else "") if x)
        rows += (f"<tr><td>{i}</td><td>{escape(it['name'])}{('<br><i>Khách chỉ định: ' + escape(req) + '</i>') if req else ''}</td>"
                 f"<td>{escape(it['code'])}</td><td>{escape(it.get('unit', ''))}</td><td class=n>{qty(l['qty_ordered'])}</td>"
                 f"<td class=n>{money(l['unit_price'])}</td><td class=n>{l['vat_rate_applied']}%</td>"
                 f"<td class=n>{money(l['qty_ordered'] * l['unit_price'])}</td></tr>")
    totals, total = _vat_rows(order, "qty_ordered", 6)
    stamp = ('<p style="border:3px solid #000;text-align:center;font-size:18pt;font-weight:bold;padding:4px">ĐƠN ĐÃ HỦY</p>'
             if order["status"] == "CANCELLED" else "")
    shipped = (f"<br>Đã xuất kho ngày {escape((order['shipped_at'] or '')[:10])}: phiếu xuất {escape(order['delivery_no'])}, "
               f"hóa đơn {escape(order['invoice_no'])}" if order["status"] == "SHIPPED" else "")
    body = f"""<div class="top"><div><b>Đơn vị bán hàng:</b> Cửa hàng vật liệu xây dựng (demo)<br><b>Bộ phận:</b> Bán hàng</div>
<div style="text-align:right">Số: <b>{escape(order['code'])}</b><br>Ngày đặt {escape(order['created_at'][:10])}</div></div>
<h1>ĐƠN ĐẶT HÀNG</h1><p class="sub">Trạng thái: {escape(STATUS_VI.get(order['status'], order['status']))}</p>{stamp}
<p>Khách hàng: <b>{escape(customer['name'] if customer else '')}</b> (mã {escape(customer['code'] if customer else '')})<br>
Điện thoại: {escape((customer['phone'] if customer else '') or '—')} · Địa chỉ: {escape((customer['address'] if customer else '') or '—')}<br>
Xuất tại kho: {escape(_warehouse_label(order['warehouse_id']))} · Nhân viên lập đơn: {escape(order['created_by'] or '—')}{shipped}
{('<br>Ghi chú: ' + escape(order['note'])) if order['note'] else ''}</p>
<table><tr><th>STT</th><th>Tên vật tư, quy cách</th><th>Mã số</th><th>ĐVT</th><th>Số lượng đặt</th><th>Đơn giá (chưa thuế)</th><th>Thuế suất GTGT</th><th>Thành tiền (chưa thuế)</th></tr>{rows}
{totals.replace("TỔNG TIỀN THANH TOÁN", "TẠM TÍNH THANH TOÁN")}</table>
<p>Bằng chữ: <b><i>{escape(money_words(total))}</i></b></p>{_vat_note(order)}
<div class=box>Cách nhận hàng (xe của đơn vị giao, gửi hãng vận chuyển hoặc khách tự lấy) chốt khi kho xuất hàng.
Khi nhận hàng, khách đọc mã nhận hàng 6 số do nhân viên bán hàng báo; không đọc mã nếu chưa nhận đủ hàng.</div>
{signatures("Khách hàng", "Nhân viên bán hàng")}
<p class="note">Đơn đặt hàng không phải hóa đơn. Số tiền thanh toán chốt trên hóa đơn lập khi xuất kho, theo số lượng thực giao
và thuế suất GTGT tại ngày xuất kho{f" (hàng xuất sau {REDUCED_TO:%d/%m/%Y} trở về 10% nếu không có văn bản gia hạn)" if reduction_active(as_date(order["tax_date"])) else ""}.</p>"""
    return HTMLResponse(page(f"Đơn đặt hàng {order['code']}", body))


@app.get("/orders/{order_id}/delivery-summary")
def delivery_summary(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    """Hàng đã xuất của một đơn (không có giá) để bên vận chuyển in phiếu giao cho xe."""
    order, customer = _shipped_order(conn, order_id)
    lines = []
    for l in order["lines"]:
        it = _item_info(l["item_id"])
        lines.append({"code": it["code"], "name": it["name"], "unit": it.get("unit", ""), "qty": l["qty_shipped"]})
    return {"code": order["code"], "delivery_no": order["delivery_no"], "invoice_no": order["invoice_no"],
            "shipped_at": order["shipped_at"], "customer": customer["name"] if customer else "",
            "packages": order["packages"], "note": order["delivery_note"], "lines": lines}


@app.post("/orders/{order_id}/cancel")
def cancel_order(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    order = _load_order(conn, order_id)
    _require_status(order, "DRAFT", "SUBMITTED", action="hủy")
    conn.execute("UPDATE sales_orders SET status = 'CANCELLED' WHERE id = ?", (order_id,))
    _event(conn, order_id, "CANCELLED", actor)
    return _load_order(conn, order_id)
