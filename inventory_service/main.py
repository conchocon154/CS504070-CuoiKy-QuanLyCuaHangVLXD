"""Inventory service: kho và tồn kho, nhập/xuất. Cổng 9102. Dịch vụ thực thể (entity service).

Gọi sang catalog-service để kiểm tra vật tư hợp lệ trước khi ghi kho.

Nhập/xuất hỗ trợ header Idempotency-Key: gửi lại cùng khóa thì không ghi lần hai mà trả lại
chứng từ đã có (replayed = true). purchasing và sales dùng khóa này để thử lại an toàn khi
không biết lần gọi trước đã thành công hay chưa (ví dụ bị timeout).

Tồn kho có hai mức: bảng stock (tổng theo kho, vật tư) và bảng stock_lots (chi tiết theo lô,
hạn dùng, vị trí kệ). Mọi lần nhập, xuất cập nhật cả hai trong cùng một giao dịch.
- Nhập: vật tư có track_lot phải kèm số lô và hạn dùng; lô đã hết hạn không cho nhập;
  một số lô chỉ có một hạn dùng.
- Xuất: tự chọn lô theo FEFO (hết hạn trước, xuất trước; lô không có hạn xếp sau, rồi
  theo ngày nhập), bỏ qua lô đã hết hạn. Lô nào xuất bao nhiêu ghi ở movement_lots.
"""

import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Iterator, Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, ConfigDict

from common.codes import MasterCode, OptionalCode
from common.observability import ensure_column, install_request_id, trace_headers
from common.security import install_guard

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("INVENTORY_DB", str(ROOT / "data" / "inventory.db"))
CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:9101")


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS warehouses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS stock (
                warehouse_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                qty REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (warehouse_id, item_id)
            );
            CREATE TABLE IF NOT EXISTS movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                warehouse_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                direction TEXT NOT NULL CHECK (direction IN ('IN', 'OUT')),
                qty REAL NOT NULL,
                reference TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            """
        )
        ensure_column(conn, "movements", "idem_key", "TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_movements_idem ON movements(idem_key) WHERE idem_key IS NOT NULL")
        # Số phiếu kho (PN-..., PX-...) để in và đối chiếu chứng từ giấy
        ensure_column(conn, "movements", "doc_no", "TEXT NOT NULL DEFAULT ''")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS stock_lots (
                warehouse_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                lot_no TEXT NOT NULL DEFAULT '',
                bin TEXT NOT NULL DEFAULT '',
                supplier_code TEXT NOT NULL DEFAULT '',
                received_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
                expiry_date TEXT,
                qty REAL NOT NULL DEFAULT 0,
                received_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                PRIMARY KEY (warehouse_id, item_id, lot_no, bin, supplier_code, received_date)
            );
            CREATE TABLE IF NOT EXISTS movement_lots (
                movement_id INTEGER NOT NULL,
                lot_no TEXT NOT NULL,
                bin TEXT NOT NULL,
                expiry_date TEXT,
                qty REAL NOT NULL
            );
            -- DB cũ chưa có chi tiết lô: chuyển tồn hiện có thành một lô không tên, không vị trí
            -- (chạy sau bước thêm nhà cung cấp, ngày nhập bên dưới)
            INSERT INTO stock_lots (warehouse_id, item_id, lot_no, bin, qty)
            SELECT s.warehouse_id, s.item_id, '', '', s.qty FROM stock s
            WHERE s.qty > 0 AND NOT EXISTS (
                SELECT 1 FROM stock_lots l WHERE l.warehouse_id = s.warehouse_id AND l.item_id = s.item_id);
            """
        )
        _migrate_lot_source(conn)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Inventory Service", version="2.5.0", lifespan=lifespan)
install_guard(app, "inventory")
install_request_id(app, "inventory")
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


class WarehouseIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    code: MasterCode = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=300)


class MovementIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    warehouse_id: int
    item_id: int
    qty: float = Field(gt=0)
    reference: str = Field(default="", max_length=100, description="Số chứng từ gốc, ví dụ mã đơn mua")
    note: str = Field(default="", max_length=300)
    doc_no: str = Field(default="", max_length=40, description="Số phiếu nhập, phiếu xuất kho (PN-2026-00001)")
    lot_no: OptionalCode = Field(default="", max_length=50, description="Số lô. Nhập: bắt buộc nếu vật tư theo dõi lô. Xuất: bỏ trống để tự chọn theo FEFO")
    expiry_date: Optional[date] = Field(default=None, description="Hạn dùng của lô (chỉ dùng khi nhập)")
    bin: OptionalCode = Field(default="", max_length=30, description="Vị trí kệ, ví dụ A-01-03")
    supplier_code: OptionalCode = Field(default="", max_length=30,
                                        description="Nhà cung cấp của lô. Nhập: ghi lại nguồn hàng. Xuất: chỉ lấy lô của nhà cung cấp này")
    received_date: Optional[date] = Field(default=None,
                                          description="Ngày nhập lô. Nhập: bỏ trống là hôm nay. Xuất: chỉ lấy lô nhập đúng ngày này")


def fetch_item(item_id: int) -> dict:
    """Gọi catalog-service để kiểm tra vật tư tồn tại và đang hoạt động."""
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


def _migrate_lot_source(conn: sqlite3.Connection) -> None:
    """DB tạo trước bản 2.4: stock_lots chưa có nhà cung cấp và ngày nhập. Tạo bảng mới với khóa
    (kho, vật tư, lô, kệ, NCC, ngày nhập), chép dữ liệu cũ (NCC để trống, ngày nhập lấy từ received_at)."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(stock_lots)")]
    if "supplier_code" not in cols:
        conn.executescript(
            """
            CREATE TABLE stock_lots_v24 (
                warehouse_id INTEGER NOT NULL, item_id INTEGER NOT NULL,
                lot_no TEXT NOT NULL DEFAULT '', bin TEXT NOT NULL DEFAULT '',
                supplier_code TEXT NOT NULL DEFAULT '',
                received_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
                expiry_date TEXT, qty REAL NOT NULL DEFAULT 0,
                received_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                PRIMARY KEY (warehouse_id, item_id, lot_no, bin, supplier_code, received_date)
            );
            INSERT INTO stock_lots_v24 (warehouse_id, item_id, lot_no, bin, supplier_code, received_date, expiry_date, qty, received_at)
            SELECT warehouse_id, item_id, lot_no, bin, '', substr(received_at, 1, 10), expiry_date, qty, received_at FROM stock_lots;
            DROP TABLE stock_lots;
            ALTER TABLE stock_lots_v24 RENAME TO stock_lots;
            """
        )
    ensure_column(conn, "movement_lots", "supplier_code", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "movement_lots", "received_date", "TEXT")


def _get_warehouse(conn: sqlite3.Connection, warehouse_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM warehouses WHERE id = ?", (warehouse_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Kho không tồn tại")
    return row


@app.get("/health")
def health():
    return {"service": "inventory", "status": "UP"}


# ---------- Kho ----------

@app.get("/warehouses")
def list_warehouses(conn: sqlite3.Connection = Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM warehouses ORDER BY code").fetchall()]


@app.get("/warehouses/{warehouse_id}")
def get_warehouse(warehouse_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    return dict(_get_warehouse(conn, warehouse_id))


@app.post("/warehouses", status_code=201)
def create_warehouse(body: WarehouseIn, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        cur = conn.execute(
            "INSERT INTO warehouses (code, name, location) VALUES (?, ?, ?)",
            (body.code, body.name, body.location),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Mã kho '{body.code}' đã tồn tại")
    return dict(_get_warehouse(conn, cur.lastrowid))


# ---------- Tồn kho ----------

@app.get("/stock")
def list_stock(
    warehouse_id: Optional[int] = None,
    item_id: Optional[int] = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    sql = "SELECT warehouse_id, item_id, qty FROM stock WHERE qty <> 0"
    params: list = []
    if warehouse_id is not None:
        sql += " AND warehouse_id = ?"
        params.append(warehouse_id)
    if item_id is not None:
        sql += " AND item_id = ?"
        params.append(item_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY item_id, warehouse_id", params).fetchall()]


@app.get("/stock/low")
def low_stock(conn: sqlite3.Connection = Depends(get_conn)):
    """Vật tư có tổng tồn (mọi kho) dưới mức tối thiểu trong catalog."""
    try:
        resp = httpx.get(f"{CATALOG_URL}/items", headers=trace_headers(), timeout=3.0)
        resp.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Dịch vụ danh mục vật tư không khả dụng")
    totals = {
        r["item_id"]: r["total"]
        for r in conn.execute("SELECT item_id, SUM(qty) AS total FROM stock GROUP BY item_id").fetchall()
    }
    result = []
    for item in resp.json():
        if item["min_stock"] <= 0:
            continue
        total = totals.get(item["id"], 0.0)
        if total < item["min_stock"]:
            result.append({
                "item_id": item["id"],
                "code": item["code"],
                "name": item["name"],
                "unit": item["unit"],
                "total_qty": total,
                "min_stock": item["min_stock"],
                "shortage": item["min_stock"] - total,
            })
    return result


@app.get("/stock/lots")
def list_stock_lots(
    warehouse_id: Optional[int] = None,
    item_id: Optional[int] = None,
    supplier_code: Optional[str] = None,
    received_date: Optional[date] = None,
    expiring_within_days: Optional[int] = Query(default=None, ge=0, description="Chỉ lấy lô hết hạn trong số ngày này (kể cả lô đã hết hạn)"),
    conn: sqlite3.Connection = Depends(get_conn),
):
    """Tồn chi tiết theo lô, hạn dùng, vị trí kệ, xếp theo thứ tự FEFO. Trạng thái: HET_HAN, SAP_HET_HAN (30 ngày), CON_HAN."""
    sql = "SELECT * FROM stock_lots WHERE qty > 0"
    params: list = []
    if warehouse_id is not None:
        sql += " AND warehouse_id = ?"
        params.append(warehouse_id)
    if item_id is not None:
        sql += " AND item_id = ?"
        params.append(item_id)
    if supplier_code:
        sql += " AND supplier_code = ?"
        params.append(supplier_code.strip().upper())
    if received_date is not None:
        sql += " AND received_date = ?"
        params.append(received_date.isoformat())
    rows = conn.execute(sql + " ORDER BY item_id, expiry_date IS NULL, expiry_date, received_date, received_at", params).fetchall()
    today = date.today()
    result = []
    for r in rows:
        lot = dict(r)
        days = (date.fromisoformat(lot["expiry_date"]) - today).days if lot["expiry_date"] else None
        if expiring_within_days is not None and (days is None or days > expiring_within_days):
            continue
        lot["days_left"] = days
        lot["status"] = "CON_HAN" if days is None or days > 30 else ("HET_HAN" if days < 0 else "SAP_HET_HAN")
        result.append(lot)
    return result


# ---------- Nhập / xuất ----------

def _check_receive_lot(conn: sqlite3.Connection, body: MovementIn, item: dict) -> None:
    if item.get("track_lot") and (not body.lot_no or body.expiry_date is None):
        raise HTTPException(422, f"Vật tư '{item['code']}' theo dõi lô: phải nhập số lô và hạn dùng")
    if body.received_date is not None and body.received_date > date.today():
        raise HTTPException(422, f"Ngày nhập {body.received_date} ở tương lai")
    if body.expiry_date is not None and body.expiry_date < date.today():
        raise HTTPException(422, f"Lô {body.lot_no or '(không số)'} đã hết hạn ngày {body.expiry_date}, không nhập kho")
    if body.lot_no:
        other = conn.execute(
            "SELECT expiry_date FROM stock_lots WHERE item_id = ? AND lot_no = ? AND IFNULL(expiry_date, '') <> ? LIMIT 1",
            (body.item_id, body.lot_no, body.expiry_date.isoformat() if body.expiry_date else ""),
        ).fetchone()
        if other is not None:
            raise HTTPException(409, f"Lô {body.lot_no} đã ghi hạn dùng {other['expiry_date'] or '(không có)'}, "
                                     f"khác hạn {body.expiry_date or '(không có)'} vừa nhập")


def _allocate_fefo(conn: sqlite3.Connection, body: MovementIn) -> list[dict]:
    """Chọn lô để xuất: hạn gần nhất trước, lô không hạn sau cùng, cùng hạn thì lô nhập trước."""
    sql = ("SELECT lot_no, bin, supplier_code, received_date, expiry_date, qty FROM stock_lots "
           "WHERE warehouse_id = ? AND item_id = ? AND qty > 0")
    params: list = [body.warehouse_id, body.item_id]
    # Khách chỉ định nguồn hàng: đúng lô, đúng kệ, đúng nhà cung cấp, đúng ngày nhập. Trong phạm vi đó vẫn FEFO
    for col, val in (("lot_no", body.lot_no), ("bin", body.bin), ("supplier_code", body.supplier_code),
                     ("received_date", body.received_date.isoformat() if body.received_date else "")):
        if val:
            sql += f" AND {col} = ?"
            params.append(val)
    lots = conn.execute(sql + " ORDER BY expiry_date IS NULL, expiry_date, received_date, received_at, lot_no, bin", params).fetchall()
    today = date.today().isoformat()
    usable = [l for l in lots if not l["expiry_date"] or l["expiry_date"] >= today]
    expired = sum(l["qty"] for l in lots) - sum(l["qty"] for l in usable)
    available = sum(l["qty"] for l in usable)
    if available < body.qty:
        cond = [x for x in (f"lô {body.lot_no}" if body.lot_no else "", f"kệ {body.bin}" if body.bin else "",
                            f"nhà cung cấp {body.supplier_code}" if body.supplier_code else "",
                            f"nhập ngày {body.received_date}" if body.received_date else "") if x]
        where = f" ({', '.join(cond)})" if cond else ""
        extra = f" ({expired:g} đã hết hạn, không được xuất)" if expired else ""
        raise HTTPException(409, f"Không đủ tồn kho còn hạn{where}: có {available:g}{extra}, yêu cầu {body.qty:g}")
    picks, need = [], body.qty
    for l in usable:
        if need <= 0:
            break
        take = min(l["qty"], need)
        picks.append({"lot_no": l["lot_no"], "bin": l["bin"], "supplier_code": l["supplier_code"],
                      "received_date": l["received_date"], "expiry_date": l["expiry_date"], "qty": take})
        need -= take
    return picks


def _movement_lots(conn: sqlite3.Connection, movement_id: int) -> list[dict]:
    rows = conn.execute("SELECT lot_no, bin, supplier_code, received_date, expiry_date, qty FROM movement_lots WHERE movement_id = ?",
                        (movement_id,))
    return [dict(r) for r in rows.fetchall()]


def _apply_movement(conn: sqlite3.Connection, body: MovementIn, direction: str, idem_key: str | None = None) -> dict:
    _get_warehouse(conn, body.warehouse_id)
    item = fetch_item(body.item_id)  # kiểm tra trước khi ghi, không giữ khóa khi gọi service khác

    # Khóa ghi ngay để hai lệnh xuất đồng thời không cùng vượt tồn
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT qty FROM stock WHERE warehouse_id = ? AND item_id = ?",
        (body.warehouse_id, body.item_id),
    ).fetchone()
    current = row["qty"] if row else 0.0

    if idem_key:
        existing = conn.execute("SELECT * FROM movements WHERE idem_key = ?", (idem_key,)).fetchone()
        if existing is not None:
            same = (existing["warehouse_id"], existing["item_id"], existing["direction"], existing["qty"]) == \
                   (body.warehouse_id, body.item_id, direction, body.qty)
            if not same:
                raise HTTPException(409, f"Idempotency-Key '{idem_key}' đã dùng cho một chứng từ khác")
            # Đã ghi ở lần gọi trước: trả lại kết quả cũ, không cộng/trừ tồn lần nữa
            return {**dict(existing), "new_qty": current, "replayed": True,
                    "lots": _movement_lots(conn, existing["id"])}

    if direction == "OUT":
        if current < body.qty:
            raise HTTPException(409, f"Không đủ tồn kho: hiện có {current:g}, yêu cầu {body.qty:g}")
        picks = _allocate_fefo(conn, body)
        new_qty = current - body.qty
        for p in picks:
            conn.execute(
                "UPDATE stock_lots SET qty = qty - ? WHERE warehouse_id = ? AND item_id = ? AND lot_no = ? AND bin = ? "
                "AND supplier_code = ? AND received_date = ?",
                (p["qty"], body.warehouse_id, body.item_id, p["lot_no"], p["bin"], p["supplier_code"], p["received_date"]),
            )
    else:
        _check_receive_lot(conn, body, item)
        expiry = body.expiry_date.isoformat() if body.expiry_date else None
        received = (body.received_date or date.today()).isoformat()
        picks = [{"lot_no": body.lot_no, "bin": body.bin, "supplier_code": body.supplier_code, "received_date": received,
                  "expiry_date": expiry, "qty": body.qty}]
        new_qty = current + body.qty
        conn.execute(
            """
            INSERT INTO stock_lots (warehouse_id, item_id, lot_no, bin, supplier_code, received_date, expiry_date, qty)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (warehouse_id, item_id, lot_no, bin, supplier_code, received_date) DO UPDATE SET qty = qty + excluded.qty
            """,
            (body.warehouse_id, body.item_id, body.lot_no, body.bin, body.supplier_code, received, expiry, body.qty),
        )

    conn.execute(
        """
        INSERT INTO stock (warehouse_id, item_id, qty) VALUES (?, ?, ?)
        ON CONFLICT (warehouse_id, item_id) DO UPDATE SET qty = excluded.qty
        """,
        (body.warehouse_id, body.item_id, new_qty),
    )
    cur = conn.execute(
        "INSERT INTO movements (warehouse_id, item_id, direction, qty, reference, note, idem_key, doc_no) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (body.warehouse_id, body.item_id, direction, body.qty, body.reference, body.note, idem_key, body.doc_no),
    )
    for p in picks:
        conn.execute(
            "INSERT INTO movement_lots (movement_id, lot_no, bin, supplier_code, received_date, expiry_date, qty) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cur.lastrowid, p["lot_no"], p["bin"], p["supplier_code"], p["received_date"], p["expiry_date"], p["qty"]),
        )
    movement = conn.execute("SELECT * FROM movements WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {**dict(movement), "new_qty": new_qty, "replayed": False, "lots": picks}


@app.post("/movements/receive", status_code=201)
def receive(body: MovementIn, idem_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
            conn: sqlite3.Connection = Depends(get_conn)):
    return _apply_movement(conn, body, "IN", idem_key)


@app.post("/movements/issue", status_code=201)
def issue(body: MovementIn, idem_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
          conn: sqlite3.Connection = Depends(get_conn)):
    return _apply_movement(conn, body, "OUT", idem_key)


@app.post("/stock/plan")
def plan_issue(body: MovementIn, conn: sqlite3.Connection = Depends(get_conn)):
    """Phương án lấy hàng cho phiếu soạn: chọn lô y như lúc xuất (FEFO, đúng nguồn hàng chỉ định) nhưng không trừ tồn."""
    _get_warehouse(conn, body.warehouse_id)
    fetch_item(body.item_id)
    return {"lots": _allocate_fefo(conn, body)}


@app.get("/movements/by-key/{idem_key}")
def movement_by_key(idem_key: str, conn: sqlite3.Connection = Depends(get_conn)):
    """Tra cứu chứng từ theo khóa idempotent: dùng để đối soát khi không chắc lần gọi trước đã ghi chưa."""
    row = conn.execute("SELECT * FROM movements WHERE idem_key = ?", (idem_key,)).fetchone()
    if row is None:
        raise HTTPException(404, "Không có chứng từ với khóa này")
    return {**dict(row), "lots": _movement_lots(conn, row["id"])}


@app.get("/movements")
def list_movements(
    warehouse_id: Optional[int] = None,
    item_id: Optional[int] = None,
    doc_no: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_conn),
):
    sql = "SELECT * FROM movements WHERE 1=1"
    params: list = []
    if doc_no:
        sql += " AND doc_no = ?"
        params.append(doc_no)
    if warehouse_id is not None:
        sql += " AND warehouse_id = ?"
        params.append(warehouse_id)
    if item_id is not None:
        sql += " AND item_id = ?"
        params.append(item_id)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return [{**dict(r), "lots": _movement_lots(conn, r["id"])} for r in conn.execute(sql, params).fetchall()]
