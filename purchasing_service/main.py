"""Purchasing service: nhà cung cấp và đơn mua hàng (phiên bản 2). Cổng 9103.

Vòng đời đơn mua:
    DRAFT --confirm--> ORDERED                (tổng tiền <= hạn mức)
    DRAFT --confirm--> PENDING_APPROVAL       (tổng tiền > hạn mức, cần QUAN_LY)
    PENDING_APPROVAL --approve--> ORDERED
    PENDING_APPROVAL --reject--> REJECTED
    ORDERED --receive (từng phần)--> ORDERED / RECEIVED
    DRAFT | PENDING_APPROVAL | ORDERED (chưa nhận hàng) --cancel--> CANCELLED

Đây là dịch vụ tác vụ (task service) điều phối quy trình mua hàng: khi nhận hàng, nó gọi
catalog-service để kiểm tra vật tư và inventory-service để ghi nhập kho, chuyển tiếp token
của người nhận hàng.

Nhận hàng an toàn khi thử lại: mỗi lần nhập một dòng được lưu trước thành phiếu PENDING
(bảng receipts) với một Idempotency-Key, rồi mới gọi kho. Nếu kho không phản hồi, phiếu giữ
PENDING; lần gọi nhận hàng sau sẽ gửi lại đúng khóa đó trước, nên kho không bao giờ nhập hai lần.

Mỗi thay đổi trạng thái được ghi vào order_events (ai làm, lúc nào, mã theo dõi request_id).

Quy trình nhận hàng chuẩn (xem docs/06-quy-trinh-nhap-kho-chuan.md):
1. Kiểm nghiệm: mỗi lần nhận lập một biên bản kiểm nghiệm KN-<năm>-<số> (tham khảo Mẫu 03-VT),
   ghi số thực giao, số đạt, số không đạt và lý do, số lô, hạn dùng, vị trí kệ.
2. Chỉ số đạt được nhập kho, dưới một số phiếu nhập kho PN-<năm>-<số> (tham khảo Mẫu 01-VT).
   Hàng không đạt trả lại nhà cung cấp, dòng đơn vẫn mở để giao bù.
3. In được biên bản và phiếu nhập: GET /inspections/{code}/print, /receiving-notes/{code}/print.
"""

import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import Iterator, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, model_validator, ConfigDict

from common.codes import Gtin, MasterCode, OptionalCode, next_doc_number
from common.observability import current_request_id, ensure_column, install_request_id, trace_headers
from common.security import AuthError, authorize, install_guard

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("PURCHASING_DB", str(ROOT / "data" / "purchasing.db"))
CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:9101")
INVENTORY_URL = os.getenv("INVENTORY_URL", "http://127.0.0.1:9102")
APPROVAL_THRESHOLD = float(os.getenv("PO_APPROVAL_THRESHOLD", "10000000"))


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                phone TEXT NOT NULL DEFAULT '',
                address TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                supplier_id INTEGER NOT NULL,
                warehouse_id INTEGER NOT NULL,
                status TEXT NOT NULL CHECK (status IN
                    ('DRAFT', 'PENDING_APPROVAL', 'ORDERED', 'RECEIVED', 'CANCELLED', 'REJECTED')),
                note TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL DEFAULT '',
                approved_by TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                received_at TEXT
            );
            CREATE TABLE IF NOT EXISTS po_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                po_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                qty_ordered REAL NOT NULL,
                qty_received REAL NOT NULL DEFAULT 0,
                unit_price REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS order_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                event TEXT NOT NULL,
                actor TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            CREATE TABLE IF NOT EXISTS receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                po_id INTEGER NOT NULL,
                line_id INTEGER NOT NULL,
                qty REAL NOT NULL,
                idem_key TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL CHECK (status IN ('PENDING', 'DONE', 'FAILED')),
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            """
        )
        ensure_column(conn, "order_events", "request_id", "TEXT NOT NULL DEFAULT ''")
        # Chi tiết lô gửi kèm phiếu nhập, để lần đối soát sau gửi lại đúng nội dung
        for col in ("doc_no", "lot_no", "bin"):
            ensure_column(conn, "receipts", col, "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "receipts", "expiry_date", "TEXT")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS inspections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                po_id INTEGER NOT NULL,
                receipt_no TEXT NOT NULL DEFAULT '',
                delivered_by TEXT NOT NULL DEFAULT '',
                inspected_by TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                inspected_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            CREATE TABLE IF NOT EXISTS inspection_lines (
                inspection_id INTEGER NOT NULL,
                line_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                qty_delivered REAL NOT NULL,
                qty_accepted REAL NOT NULL,
                qty_rejected REAL NOT NULL,
                reject_reason TEXT NOT NULL DEFAULT '',
                lot_no TEXT NOT NULL DEFAULT '',
                expiry_date TEXT,
                bin TEXT NOT NULL DEFAULT ''
            );
            """
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Purchasing Service", version="2.4.0", lifespan=lifespan)
install_guard(app, "purchasing")
install_request_id(app, "purchasing")
Instrumentator().instrument(app).expose(app)


def get_conn() -> Iterator[sqlite3.Connection]:
    # FastAPI có thể tạo và đóng dependency ở hai thread khác nhau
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
    """Tên người dùng từ token. Đã được middleware kiểm tra; ở đây chỉ lấy tên để ghi nhật ký."""
    try:
        return authorize(request.headers.get("authorization"))["sub"]
    except AuthError as e:
        raise HTTPException(e.status, e.detail)


class SupplierIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    code: MasterCode = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=300)


class NewItemSpec(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    """Hàng chưa có trong danh mục: chỉ cần tên và đơn vị, mã do catalog tự sinh (trùng tên thì dùng lại mã cũ)."""
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(min_length=1, max_length=20)
    category: str = Field(default="", max_length=100)
    barcode: Gtin = Field(default=None)
    track_lot: bool = False


class LineIn(BaseModel):
    item_id: Optional[int] = Field(default=None, description="Vật tư đã có trong danh mục")
    new_item: Optional[NewItemSpec] = Field(default=None, description="Hoặc hàng mới: hệ thống tự cấp mã")
    qty: float = Field(gt=0)
    unit_price: Optional[float] = Field(default=None, ge=0, description="Bỏ trống để lấy đơn giá từ catalog")

    @model_validator(mode="after")
    def _one_item(self):
        if (self.item_id is None) == (self.new_item is None):
            raise ValueError("Mỗi dòng chọn vật tư có sẵn (item_id) hoặc khai báo hàng mới (new_item), không cả hai")
        return self


class OrderIn(BaseModel):
    supplier_id: int
    warehouse_id: int
    note: str = Field(default="", max_length=300)
    lines: list[LineIn] = Field(min_length=1)


class ReceiveLine(BaseModel):
    line_id: int
    qty: float = Field(ge=0, description="Số lượng đạt, được nhập kho")
    qty_rejected: float = Field(default=0, ge=0, description="Số lượng không đạt, trả lại nhà cung cấp")
    reject_reason: str = Field(default="", max_length=200)
    lot_no: OptionalCode = Field(default="", max_length=50)
    expiry_date: Optional[date] = None
    bin: OptionalCode = Field(default="", max_length=30, description="Vị trí kệ cất hàng, ví dụ A-01-03")

    @model_validator(mode="after")
    def _check(self):
        if self.qty + self.qty_rejected <= 0:
            raise ValueError("Dòng nhận hàng phải có số lượng đạt hoặc không đạt lớn hơn 0")
        if self.qty_rejected > 0 and not self.reject_reason.strip():
            raise ValueError("Có hàng không đạt thì phải ghi lý do")
        return self


class ReceiveIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    lines: list[ReceiveLine] = Field(min_length=1)
    delivered_by: str = Field(default="", max_length=100, description="Người giao hàng")
    note: str = Field(default="", max_length=300, description="Ý kiến ban kiểm nghiệm")


class ReasonIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    reason: str = Field(default="", max_length=300)


# ---------- Gọi service khác ----------

def _check_item(item_id: int) -> dict:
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


def _resolve_item(spec: NewItemSpec, unit_price: Optional[float], token: Optional[str]) -> dict:
    """Nhờ catalog tìm vật tư trùng tên hoặc mã vạch; chưa có thì catalog tạo mới với mã tự sinh."""
    headers = trace_headers()
    if token:
        headers["Authorization"] = token
    body = {**spec.model_dump(), "unit_price": unit_price or 0}
    try:
        resp = httpx.post(f"{CATALOG_URL}/items/resolve", json=body, headers=headers, timeout=5.0)
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ danh mục vật tư không khả dụng, chưa tạo đơn")
    if resp.status_code >= 400:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise HTTPException(resp.status_code if resp.status_code < 500 else 502, f"Không cấp được mã cho '{spec.name}': {detail}")
    return resp.json()


def _check_warehouse(warehouse_id: int) -> None:
    try:
        resp = httpx.get(f"{INVENTORY_URL}/warehouses/{warehouse_id}", headers=trace_headers(), timeout=3.0)
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ kho không khả dụng")
    if resp.status_code == 404:
        raise HTTPException(404, f"Kho {warehouse_id} không tồn tại")
    if resp.status_code >= 400:
        raise HTTPException(502, f"Inventory trả về lỗi {resp.status_code}")


def _item_info(item_id: int) -> dict:
    """Mã, tên, đơn vị để in chứng từ. Lấy cả vật tư đã ngừng dùng; catalog lỗi thì in mã nội bộ."""
    try:
        resp = httpx.get(f"{CATALOG_URL}/items/{item_id}", headers=trace_headers(), timeout=3.0)
        if resp.status_code == 200:
            return resp.json()
    except httpx.HTTPError:
        pass
    return {"id": item_id, "code": f"#{item_id}", "name": "(không đọc được danh mục)", "unit": ""}


def _warehouse_label(warehouse_id: int) -> str:
    try:
        resp = httpx.get(f"{INVENTORY_URL}/warehouses/{warehouse_id}", headers=trace_headers(), timeout=3.0)
        if resp.status_code == 200:
            w = resp.json()
            return f"{w['code']} - {w['name']}"
    except httpx.HTTPError:
        pass
    return f"mã kho {warehouse_id}"


def _post_receipt(warehouse_id: int, item_id: int, qty: float, reference: str, token: str | None,
                  idem_key: str | None = None, details: dict | None = None) -> None:
    """Gọi inventory nhập kho với token của người nhận hàng và khóa idempotent.

    Lỗi 5xx hoặc không kết nối được: ném 503 (chưa biết kho đã ghi hay chưa).
    Lỗi 4xx: ném lại đúng mã (kho chắc chắn chưa ghi).
    """
    payload = {"warehouse_id": warehouse_id, "item_id": item_id, "qty": qty, "reference": reference, **(details or {})}
    headers = trace_headers({"Idempotency-Key": idem_key} if idem_key else None)
    if token:
        headers["Authorization"] = token
    for attempt in range(2):  # thử lại một lần khi lỗi mạng: an toàn vì cùng khóa idempotent
        try:
            resp = httpx.post(f"{INVENTORY_URL}/movements/receive", json=payload, headers=headers, timeout=5.0)
            break
        except httpx.HTTPError:
            if attempt == 1 or not idem_key:
                raise HTTPException(503, "Dịch vụ kho không phản hồi, phiếu nhập đang chờ đối soát")
    if resp.status_code >= 500:
        raise HTTPException(503, f"Dịch vụ kho lỗi {resp.status_code}, phiếu nhập đang chờ đối soát")
    if resp.status_code >= 400:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise HTTPException(resp.status_code, f"Nhập kho thất bại: {detail}")


# ---------- Helpers ----------

def _load_order(conn: sqlite3.Connection, order_id: int) -> dict:
    row = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Đơn mua không tồn tại")
    order = dict(row)
    lines = conn.execute("SELECT * FROM po_lines WHERE po_id = ? ORDER BY id", (order_id,)).fetchall()
    order["lines"] = [dict(l) for l in lines]
    order["total"] = sum(l["qty_ordered"] * l["unit_price"] for l in order["lines"])
    order["needs_approval"] = order["total"] > APPROVAL_THRESHOLD
    return order


def _set_status(conn: sqlite3.Connection, order_id: int, status: str, actor: str = "", detail: str = "") -> None:
    conn.execute("UPDATE purchase_orders SET status = ? WHERE id = ?", (status, order_id))
    _event(conn, order_id, status, actor, detail)


def _event(conn: sqlite3.Connection, order_id: int, event: str, actor: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO order_events (order_id, event, actor, detail, request_id) VALUES (?, ?, ?, ?, ?)",
        (order_id, event, actor, detail, current_request_id()),
    )


def _require_status(order: dict, *allowed: str, action: str) -> None:
    if order["status"] not in allowed:
        raise HTTPException(409, f"Không {action} được đơn ở trạng thái {order['status']}")


@app.get("/health")
def health():
    return {"service": "purchasing", "status": "UP", "approval_threshold": APPROVAL_THRESHOLD}


# ---------- Nhà cung cấp ----------

@app.get("/suppliers")
def list_suppliers(conn: sqlite3.Connection = Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM suppliers ORDER BY code").fetchall()]


@app.post("/suppliers", status_code=201)
def create_supplier(body: SupplierIn, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        cur = conn.execute(
            "INSERT INTO suppliers (code, name, phone, address) VALUES (?, ?, ?, ?)",
            (body.code, body.name, body.phone, body.address),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Mã nhà cung cấp '{body.code}' đã tồn tại")
    return dict(conn.execute("SELECT * FROM suppliers WHERE id = ?", (cur.lastrowid,)).fetchone())


# ---------- Đơn mua ----------

@app.get("/orders")
def list_orders(status: Optional[str] = None, conn: sqlite3.Connection = Depends(get_conn)):
    sql = "SELECT id FROM purchase_orders"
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
    _load_order(conn, order_id)  # 404 nếu không có
    rows = conn.execute("SELECT * FROM order_events WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()
    return [dict(r) for r in rows]


@app.get("/orders/{order_id}/receipts")
def order_receipts(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _load_order(conn, order_id)
    rows = conn.execute("SELECT * FROM receipts WHERE po_id = ? ORDER BY id", (order_id,)).fetchall()
    return [dict(r) for r in rows]


@app.post("/orders", status_code=201)
def create_order(body: OrderIn, request: Request, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    supplier = conn.execute("SELECT id FROM suppliers WHERE id = ?", (body.supplier_id,)).fetchone()
    if supplier is None:
        raise HTTPException(404, "Nhà cung cấp không tồn tại")
    _check_warehouse(body.warehouse_id)

    # Kiểm tra vật tư có sẵn trước, rồi mới cấp mã cho hàng mới, để lỗi ở dòng có sẵn không để lại mã thừa
    known = {i: _check_item(line.item_id) for i, line in enumerate(body.lines) if line.item_id is not None}
    new_items = []
    for i, line in enumerate(body.lines):
        if line.new_item is not None:
            resolved = _resolve_item(line.new_item, line.unit_price, request.headers.get("authorization"))
            known[i] = resolved["item"]
            new_items.append({"line": i + 1, "code": resolved["item"]["code"], "name": resolved["item"]["name"],
                              "created": resolved["created"], "matched_by": resolved["matched_by"]})
    priced_lines = []
    for i, line in enumerate(body.lines):
        item = known[i]
        line.item_id = item["id"]
        price = line.unit_price if line.unit_price is not None else item["unit_price"]
        priced_lines.append((line, price))

    cur = conn.execute(
        "INSERT INTO purchase_orders (code, supplier_id, warehouse_id, status, note, created_by) VALUES (?, ?, ?, 'DRAFT', ?, ?)",
        (next_doc_number(conn, "PO"), body.supplier_id, body.warehouse_id, body.note, actor),
    )
    order_id = cur.lastrowid
    for line, price in priced_lines:
        conn.execute(
            "INSERT INTO po_lines (po_id, item_id, qty_ordered, unit_price) VALUES (?, ?, ?, ?)",
            (order_id, line.item_id, line.qty, price),
        )
    _event(conn, order_id, "CREATED", actor,
           "; ".join(f"dòng {n['line']}: {'tạo mã' if n['created'] else 'dùng mã có sẵn'} {n['code']}" for n in new_items))
    return {**_load_order(conn, order_id), "new_items": new_items}


@app.post("/orders/{order_id}/confirm")
def confirm_order(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    order = _load_order(conn, order_id)
    _require_status(order, "DRAFT", action="xác nhận")
    if order["needs_approval"]:
        _set_status(conn, order_id, "PENDING_APPROVAL", actor, f"Tổng {order['total']:.0f} > hạn mức {APPROVAL_THRESHOLD:.0f}")
    else:
        _set_status(conn, order_id, "ORDERED", actor, f"Tổng {order['total']:.0f} trong hạn mức")
    return _load_order(conn, order_id)


@app.post("/orders/{order_id}/approve")
def approve_order(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    order = _load_order(conn, order_id)
    _require_status(order, "PENDING_APPROVAL", action="duyệt")
    conn.execute("UPDATE purchase_orders SET approved_by = ? WHERE id = ?", (actor, order_id))
    _set_status(conn, order_id, "ORDERED", actor, "Đã duyệt")
    return _load_order(conn, order_id)


@app.post("/orders/{order_id}/reject")
def reject_order(order_id: int, body: ReasonIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    order = _load_order(conn, order_id)
    _require_status(order, "PENDING_APPROVAL", action="từ chối")
    _set_status(conn, order_id, "REJECTED", actor, body.reason or "Không có lý do")
    return _load_order(conn, order_id)


def _apply_receipt(conn: sqlite3.Connection, order: dict, receipt: dict, token: str | None, actor: str) -> None:
    """Gửi một phiếu nhập (đã lưu PENDING) sang kho. Thành công thì DONE và cộng số đã nhận."""
    line = next(l for l in order["lines"] if l["id"] == receipt["line_id"])
    try:
        details = {k: receipt.get(k) for k in ("doc_no", "lot_no", "expiry_date", "bin") if receipt.get(k)}
        # Ghi nguồn hàng vào lô: khách có thể chỉ định mua hàng của đúng nhà cung cấp này
        supplier = conn.execute("SELECT code FROM suppliers WHERE id = ?", (order["supplier_id"],)).fetchone()
        if supplier is not None:
            details["supplier_code"] = supplier["code"]
        _post_receipt(order["warehouse_id"], line["item_id"], receipt["qty"], reference=order["code"],
                      token=token, idem_key=receipt["idem_key"], details=details)
    except HTTPException as e:
        if e.status_code >= 500:
            # Không biết kho đã ghi hay chưa: giữ PENDING, lần sau gửi lại đúng khóa này
            _event(conn, order["id"], "RECEIPT_PENDING", actor, f"{receipt['idem_key']}: {e.detail}")
        else:
            conn.execute("UPDATE receipts SET status = 'FAILED', detail = ? WHERE id = ?", (str(e.detail), receipt["id"]))
        conn.commit()
        raise
    conn.execute("UPDATE receipts SET status = 'DONE' WHERE id = ?", (receipt["id"],))
    conn.execute("UPDATE po_lines SET qty_received = qty_received + ? WHERE id = ?", (receipt["qty"], receipt["line_id"]))
    _event(conn, order["id"], "RECEIVED_LINE", actor, f"dòng {receipt['line_id']}: {receipt['qty']} ({receipt['idem_key']})")
    conn.commit()  # khớp với kho: dòng này đã nhập thành công


@app.post("/orders/{order_id}/receive")
def receive_order(order_id: int, body: ReceiveIn, request: Request, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Nhận hàng theo từng dòng. Mỗi dòng commit riêng (không atomic toàn đơn), có khóa idempotent."""
    token = request.headers.get("authorization")
    order = _load_order(conn, order_id)
    _require_status(order, "ORDERED", action="nhận hàng")

    # 1. Đối soát các phiếu còn treo từ lần trước, bằng đúng khóa cũ
    pending = [dict(r) for r in conn.execute(
        "SELECT * FROM receipts WHERE po_id = ? AND status = 'PENDING' ORDER BY id", (order_id,)).fetchall()]
    for receipt in pending:
        _apply_receipt(conn, order, receipt, token, actor)
    if pending:
        order = _load_order(conn, order_id)

    # 2. Kiểm tra số lượng, lô, hạn dùng trước khi ghi bất cứ gì
    lines_by_id = {l["id"]: l for l in order["lines"]}
    for rl in body.lines:
        line = lines_by_id.get(rl.line_id)
        if line is None:
            raise HTTPException(422, f"Dòng {rl.line_id} không thuộc đơn {order['code']}")
        remaining = line["qty_ordered"] - line["qty_received"]
        if rl.qty > remaining:
            raise HTTPException(422, f"Dòng {rl.line_id}: chỉ còn {remaining:g} chưa nhận, yêu cầu {rl.qty:g}")
        if rl.qty > 0:
            item = _check_item(line["item_id"])
            if item.get("track_lot") and (not rl.lot_no or rl.expiry_date is None):
                raise HTTPException(422, f"Vật tư '{item['code']}' theo dõi lô: phải nhập số lô và hạn dùng")
            if rl.expiry_date is not None and rl.expiry_date < date.today():
                raise HTTPException(422, f"Dòng {rl.line_id}: lô đã hết hạn ngày {rl.expiry_date}, phải ghi là không đạt")

    # 3. Lập biên bản kiểm nghiệm và cấp số phiếu nhập (chỉ khi có hàng đạt), lưu trước khi gọi kho
    receipt_no = next_doc_number(conn, "PN") if any(rl.qty > 0 for rl in body.lines) else ""
    inspection_code = next_doc_number(conn, "KN")
    cur = conn.execute(
        "INSERT INTO inspections (code, po_id, receipt_no, delivered_by, inspected_by, note) VALUES (?, ?, ?, ?, ?, ?)",
        (inspection_code, order_id, receipt_no, body.delivered_by, actor, body.note),
    )
    inspection_id = cur.lastrowid
    for rl in body.lines:
        conn.execute(
            "INSERT INTO inspection_lines (inspection_id, line_id, item_id, qty_delivered, qty_accepted, qty_rejected, "
            "reject_reason, lot_no, expiry_date, bin) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (inspection_id, rl.line_id, lines_by_id[rl.line_id]["item_id"], rl.qty + rl.qty_rejected, rl.qty,
             rl.qty_rejected, rl.reject_reason.strip(), rl.lot_no,
             rl.expiry_date.isoformat() if rl.expiry_date else None, rl.bin),
        )
    rejected = sum(rl.qty_rejected for rl in body.lines)
    _event(conn, order_id, "INSPECTED", actor,
           f"{inspection_code}: đạt {sum(rl.qty for rl in body.lines):g}, không đạt {rejected:g}"
           + (f", phiếu nhập {receipt_no}" if receipt_no else ""))
    conn.commit()

    # 4. Mỗi dòng có hàng đạt: lưu phiếu PENDING trước, rồi mới gọi kho
    for rl in body.lines:
        if rl.qty <= 0:
            continue
        key = f"{order['code']}-R{uuid.uuid4().hex[:10]}"
        expiry = rl.expiry_date.isoformat() if rl.expiry_date else None
        cur = conn.execute(
            "INSERT INTO receipts (po_id, line_id, qty, idem_key, status, doc_no, lot_no, expiry_date, bin) "
            "VALUES (?, ?, ?, ?, 'PENDING', ?, ?, ?, ?)",
            (order_id, rl.line_id, rl.qty, key, receipt_no, rl.lot_no, expiry, rl.bin),
        )
        conn.commit()
        _apply_receipt(conn, order, {"id": cur.lastrowid, "line_id": rl.line_id, "qty": rl.qty, "idem_key": key,
                                     "doc_no": receipt_no, "lot_no": rl.lot_no, "expiry_date": expiry, "bin": rl.bin},
                       token, actor)

    updated = _load_order(conn, order_id)
    if all(l["qty_received"] >= l["qty_ordered"] for l in updated["lines"]):
        conn.execute("UPDATE purchase_orders SET received_at = ? WHERE id = ?",
                     (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), order_id))
        _set_status(conn, order_id, "RECEIVED", actor, "Đã nhận đủ")
        updated = _load_order(conn, order_id)
    return updated


@app.post("/orders/{order_id}/cancel")
def cancel_order(order_id: int, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    order = _load_order(conn, order_id)
    _require_status(order, "DRAFT", "PENDING_APPROVAL", "ORDERED", action="hủy")
    if any(l["qty_received"] > 0 for l in order["lines"]):
        raise HTTPException(409, "Đơn đã nhận một phần hàng, không hủy được")
    if conn.execute("SELECT 1 FROM receipts WHERE po_id = ? AND status = 'PENDING'", (order_id,)).fetchone():
        raise HTTPException(409, "Đơn còn phiếu nhập chờ đối soát với kho, chưa hủy được")
    _set_status(conn, order_id, "CANCELLED", actor)
    return _load_order(conn, order_id)


# ---------- Chứng từ nhận hàng: biên bản kiểm nghiệm, phiếu nhập kho ----------

def _inspection(conn: sqlite3.Connection, code: str) -> dict:
    row = conn.execute("SELECT * FROM inspections WHERE code = ?", (code,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Không có biên bản kiểm nghiệm {code}")
    data = dict(row)
    data["lines"] = [dict(r) for r in conn.execute(
        "SELECT * FROM inspection_lines WHERE inspection_id = ? ORDER BY rowid", (row["id"],)).fetchall()]
    data["order_code"] = conn.execute("SELECT code FROM purchase_orders WHERE id = ?", (row["po_id"],)).fetchone()["code"]
    return data


@app.get("/orders/{order_id}/inspections")
def order_inspections(order_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _load_order(conn, order_id)
    codes = [r["code"] for r in conn.execute("SELECT code FROM inspections WHERE po_id = ? ORDER BY id", (order_id,))]
    return [_inspection(conn, c) for c in codes]


@app.get("/inspections/{code}")
def get_inspection(code: str, conn: sqlite3.Connection = Depends(get_conn)):
    return _inspection(conn, code.upper())


@app.get("/receiving-notes/{code}")
def get_receiving_note(code: str, conn: sqlite3.Connection = Depends(get_conn)):
    """Phiếu nhập kho: chỉ gồm các dòng kho đã ghi thành công (receipts DONE) mang số phiếu này."""
    code = code.upper()
    rows = conn.execute("SELECT * FROM receipts WHERE doc_no = ? ORDER BY id", (code,)).fetchall()
    if not rows:
        raise HTTPException(404, f"Không có phiếu nhập kho {code}")
    order = _load_order(conn, rows[0]["po_id"])
    insp = conn.execute("SELECT * FROM inspections WHERE receipt_no = ?", (code,)).fetchone()
    supplier = conn.execute("SELECT * FROM suppliers WHERE id = ?", (order["supplier_id"],)).fetchone()
    lines_by_id = {l["id"]: l for l in order["lines"]}
    insp_lines = {}
    if insp is not None:
        for l in conn.execute("SELECT * FROM inspection_lines WHERE inspection_id = ?", (insp["id"],)):
            insp_lines[l["line_id"]] = dict(l)
    lines = []
    for r in rows:
        po_line = lines_by_id[r["line_id"]]
        lines.append({
            "line_id": r["line_id"], "item_id": po_line["item_id"], "status": r["status"],
            "qty_document": insp_lines.get(r["line_id"], {}).get("qty_delivered", r["qty"]),
            "qty": r["qty"], "unit_price": po_line["unit_price"], "amount": r["qty"] * po_line["unit_price"],
            "lot_no": r["lot_no"], "expiry_date": r["expiry_date"], "bin": r["bin"],
        })
    done = [l for l in lines if l["status"] == "DONE"]
    return {
        "code": code, "order_code": order["code"], "warehouse_id": order["warehouse_id"],
        "supplier": dict(supplier) if supplier else None,
        "inspection_code": insp["code"] if insp else "", "delivered_by": insp["delivered_by"] if insp else "",
        "received_by": insp["inspected_by"] if insp else "", "date": rows[0]["created_at"][:10],
        "lines": lines, "total": sum(l["amount"] for l in done), "complete": len(done) == len(lines),
    }


def _money(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


_PRINT_CSS = """
body{font-family:"Times New Roman",serif;font-size:13pt;margin:20mm 18mm;color:#000}
.top{display:flex;justify-content:space-between;font-size:11pt}
h1{text-align:center;font-size:17pt;margin:14px 0 2px}.sub{text-align:center;margin:0 0 12px}
table{width:100%;border-collapse:collapse;margin:10px 0}th,td{border:1px solid #000;padding:4px 6px;font-size:11.5pt}
th{background:#eee}td.n{text-align:right}.sign{display:flex;justify-content:space-around;margin-top:24px;text-align:center}
.sign div{width:24%}.sign small{display:block;font-style:italic}.note{font-size:10pt;font-style:italic;margin-top:30px}
@media print{body{margin:12mm}}
"""


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><html lang=vi><head><meta charset=utf-8><title>{escape(title)}</title>"
                        f"<style>{_PRINT_CSS}</style></head><body>{body}</body></html>")


def _signatures(*names: str) -> str:
    return '<div class="sign">' + "".join(f"<div><b>{escape(n)}</b><small>(Ký, họ tên)</small></div>" for n in names) + "</div>"


@app.get("/receiving-notes/{code}/print", response_class=HTMLResponse)
def print_receiving_note(code: str, conn: sqlite3.Connection = Depends(get_conn)):
    note = get_receiving_note(code, conn)
    rows = ""
    for i, l in enumerate(note["lines"], 1):
        item = _item_info(l["item_id"])
        lot = " · ".join(x for x in (f"Lô {l['lot_no']}" if l["lot_no"] else "",
                                       f"HD {l['expiry_date']}" if l["expiry_date"] else "",
                                       f"Kệ {l['bin']}" if l["bin"] else "") if x)
        flag = "" if l["status"] == "DONE" else f" <i>(chưa vào kho: {escape(l['status'])})</i>"
        rows += (f"<tr><td>{i}</td><td>{escape(item['name'])}{('<br><small>' + escape(lot) + '</small>') if lot else ''}{flag}</td>"
                 f"<td>{escape(item['code'])}</td><td>{escape(item.get('unit', ''))}</td>"
                 f"<td class=n>{l['qty_document']:g}</td><td class=n>{l['qty']:g}</td>"
                 f"<td class=n>{_money(l['unit_price'])}</td><td class=n>{_money(l['amount'])}</td></tr>")
    sup = note["supplier"] or {}
    body = (f'<div class="top"><div><b>Đơn vị:</b> ................<br><b>Bộ phận:</b> Kho</div>'
            f'<div style="text-align:center"><b>Mẫu số 01-VT</b><br><small>(tham khảo Phụ lục I, TT 99/2025/TT-BTC)</small></div></div>'
            f'<h1>PHIẾU NHẬP KHO</h1><p class="sub">Ngày {note["date"]} &nbsp;·&nbsp; Số: <b>{escape(note["code"])}</b></p>'
            f'<p>Họ và tên người giao: {escape(note["delivered_by"] or "................")}<br>'
            f'Theo đơn mua số <b>{escape(note["order_code"])}</b> của {escape(sup.get("name", ""))} ({escape(sup.get("code", ""))}); '
            f'biên bản kiểm nghiệm số {escape(note["inspection_code"])}<br>Nhập tại kho: {escape(_warehouse_label(note["warehouse_id"]))}</p>'
            f'<table><tr><th rowspan=2>STT</th><th rowspan=2>Tên vật tư, quy cách</th><th rowspan=2>Mã số</th><th rowspan=2>ĐVT</th>'
            f'<th colspan=2>Số lượng</th><th rowspan=2>Đơn giá (chưa thuế)</th><th rowspan=2>Thành tiền</th></tr>'
            f'<tr><th>Theo chứng từ</th><th>Thực nhập</th></tr>{rows}'
            f'<tr><td></td><td><b>Cộng</b></td><td colspan=5></td><td class=n><b>{_money(note["total"])}</b></td></tr></table>'
            + _signatures("Người lập phiếu", "Người giao hàng", "Thủ kho", "Kế toán trưởng")
            + '<p class="note">"Theo chứng từ" là số thực giao ghi trong biên bản kiểm nghiệm; "Thực nhập" là số đạt đã vào kho. '
               'Giá nhập kho là giá chưa thuế GTGT: thuế GTGT đầu vào ghi trên hóa đơn của nhà cung cấp được khấu trừ, '
               'không cộng vào giá trị hàng nhập.</p>')
    return _page(f"Phiếu nhập kho {note['code']}", body)


@app.get("/inspections/{code}/print", response_class=HTMLResponse)
def print_inspection(code: str, conn: sqlite3.Connection = Depends(get_conn)):
    insp = _inspection(conn, code.upper())
    rows = ""
    for i, l in enumerate(insp["lines"], 1):
        item = _item_info(l["item_id"])
        lot = " · ".join(x for x in (l["lot_no"] and f"Lô {l['lot_no']}", l["expiry_date"] and f"HD {l['expiry_date']}") if x)
        rows += (f"<tr><td>{i}</td><td>{escape(item['name'])}{('<br><small>' + escape(lot) + '</small>') if lot else ''}</td>"
                 f"<td>{escape(item['code'])}</td><td>{escape(item.get('unit', ''))}</td>"
                 f"<td class=n>{l['qty_delivered']:g}</td><td class=n>{l['qty_accepted']:g}</td>"
                 f"<td class=n>{l['qty_rejected']:g}</td><td>{escape(l['reject_reason'])}</td></tr>")
    body = (f'<div class="top"><div><b>Đơn vị:</b> ................<br><b>Bộ phận:</b> Kho</div>'
            f'<div style="text-align:center"><b>Mẫu số 03-VT</b><br><small>(tham khảo Phụ lục I, TT 99/2025/TT-BTC)</small></div></div>'
            f'<h1>BIÊN BẢN KIỂM NGHIỆM</h1><p class="sub">(Vật tư, công cụ, sản phẩm, hàng hóa)<br>'
            f'Ngày {insp["inspected_at"][:10]} &nbsp;·&nbsp; Số: <b>{escape(insp["code"])}</b></p>'
            f'<p>Căn cứ đơn mua số <b>{escape(insp["order_code"])}</b>. Người giao hàng: {escape(insp["delivered_by"] or "................")}<br>'
            f'Người kiểm nghiệm (thủ kho): {escape(insp["inspected_by"])}. Phiếu nhập kho kèm theo: {escape(insp["receipt_no"] or "không có (không có hàng đạt)")}</p>'
            f'<table><tr><th>STT</th><th>Tên vật tư, quy cách</th><th>Mã số</th><th>ĐVT</th><th>Số thực giao</th>'
            f'<th>Đúng quy cách, phẩm chất</th><th>Không đúng quy cách, phẩm chất</th><th>Lý do</th></tr>{rows}</table>'
            f'<p><b>Ý kiến của ban kiểm nghiệm:</b> {escape(insp["note"] or "................")}</p>'
            + _signatures("Đại diện kỹ thuật", "Thủ kho", "Trưởng ban"))
    return _page(f"Biên bản kiểm nghiệm {insp['code']}", body)
