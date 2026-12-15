"""Catalog service: danh mục vật tư (dữ liệu gốc về vật tư). Cổng 9101."""

import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Iterator, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Response
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, ConfigDict

from common.codes import AutoCode, Gtin, code_prefix, name_key, next_item_code
from common.observability import ensure_column, install_request_id
from common.security import install_guard
from common.tax import effective_rate, today

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("CATALOG_DB", str(ROOT / "data" / "catalog.db"))


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                unit TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '',
                min_stock REAL NOT NULL DEFAULT 0,
                unit_price REAL NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        # Mã vạch nhà sản xuất (GTIN), tùy chọn. Duy nhất trên toàn danh mục, kể cả vật tư đã ngừng dùng.
        ensure_column(conn, "items", "barcode", "TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_items_barcode ON items(barcode) WHERE barcode IS NOT NULL")
        # Hàng có hạn dùng (xi măng, keo, sơn...) phải nhập kèm số lô và hạn dùng, xuất theo hạn gần nhất trước
        ensure_column(conn, "items", "track_lot", "INTEGER NOT NULL DEFAULT 0")
        # Khóa so trùng theo tên + đơn vị (bỏ dấu, bỏ khoảng trắng): chặn một món hàng mang hai mã
        ensure_column(conn, "items", "name_key", "TEXT")
        for row in conn.execute("SELECT id, name, unit FROM items WHERE name_key IS NULL").fetchall():
            conn.execute("UPDATE items SET name_key = ? WHERE id = ?", (name_key(row[1], row[2]), row[0]))
        conn.execute("CREATE INDEX IF NOT EXISTS ix_items_name_key ON items(name_key)")
        # Thuế GTGT: thuế suất gốc theo Luật 48/2024 và cờ được giảm 2% theo NQ 204/2025 (xem common/tax.py)
        ensure_column(conn, "items", "vat_rate", "INTEGER NOT NULL DEFAULT 10")
        ensure_column(conn, "items", "vat_reducible", "INTEGER NOT NULL DEFAULT 1")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Catalog Service", version="2.3.0", lifespan=lifespan)
install_guard(app, "catalog")
install_request_id(app, "catalog")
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


class ItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    code: AutoCode = Field(default=None, max_length=50,
                           description="Mã vật tư. Bỏ trống để hệ thống tự sinh theo nhóm, ví dụ XM-0001. Không đổi sau khi tạo")
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(min_length=1, max_length=20)
    category: str = Field(default="", max_length=100)
    min_stock: float = Field(default=0, ge=0, description="Mức tồn tối thiểu, dưới mức này sẽ cảnh báo")
    unit_price: float = Field(default=0, ge=0, description="Đơn giá tham khảo")
    barcode: Gtin = Field(default=None, description="Mã vạch GTIN/EAN in trên bao bì, nếu có")
    track_lot: bool = Field(default=False, description="Theo dõi lô và hạn dùng: nhập kho bắt buộc có số lô, hạn dùng")
    vat_rate: Optional[Literal[0, 5, 10]] = Field(default=None, description="Thuế suất GTGT gốc (%) theo Luật Thuế GTGT 2024. "
                                                  "Bỏ trống: tạo mới lấy 10%, sửa thì giữ như cũ")
    vat_reducible: Optional[bool] = Field(default=None, description="Được giảm 10% còn 8% theo NQ 204/2025. Sai với sản phẩm "
                                          "kim loại (thép, tôn...) và khai khoáng (cát, đá, sỏi): Phụ lục I NĐ 174/2025. "
                                          "Bỏ trống: tạo mới lấy có, sửa thì giữ như cũ")


class ItemOut(ItemIn):
    code: str
    id: int
    active: bool
    vat_rate: int
    vat_reducible: bool
    vat_rate_now: int = Field(description="Thuế suất áp dụng hôm nay (%)")


class NewItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " coi như bỏ trống
    """Vật tư khai báo ngay khi lập đơn mua: chỉ cần tên và đơn vị, mã do hệ thống cấp."""
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(min_length=1, max_length=20)
    category: str = Field(default="", max_length=100)
    barcode: Gtin = Field(default=None)
    track_lot: bool = False
    unit_price: float = Field(default=0, ge=0)
    min_stock: float = Field(default=0, ge=0)
    vat_rate: Optional[Literal[0, 5, 10]] = None
    vat_reducible: Optional[bool] = None


def _row_to_item(row: sqlite3.Row) -> dict:
    data = dict(row)
    data.pop("name_key", None)
    data["active"] = bool(data["active"])
    data["track_lot"] = bool(data.get("track_lot", 0))
    data["vat_reducible"] = bool(data.get("vat_reducible", 1))
    data["vat_rate_now"] = effective_rate(data.get("vat_rate", 10), data["vat_reducible"], today())
    return data


@app.get("/health")
def health():
    return {"service": "catalog", "status": "UP"}


@app.get("/items", response_model=list[ItemOut])
def list_items(
    q: Optional[str] = None,
    category: Optional[str] = None,
    include_inactive: bool = False,
    conn: sqlite3.Connection = Depends(get_conn),
):
    sql = "SELECT * FROM items WHERE 1=1"
    params: list = []
    if not include_inactive:
        sql += " AND active = 1"
    if q:
        sql += " AND (code LIKE ? OR name LIKE ? OR barcode = ?)"
        params += [f"%{q}%", f"%{q}%", q.strip()]
    if category:
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY code"
    return [_row_to_item(r) for r in conn.execute(sql, params).fetchall()]


@app.get("/items/lookup/{value}", response_model=ItemOut)
def lookup_item(value: str, conn: sqlite3.Connection = Depends(get_conn)):
    """Tra đúng một vật tư theo mã vật tư hoặc mã vạch (dùng khi gõ mã hay quét nhãn).

    Khác ô tìm kiếm: tìm kiếm khớp một phần ("OC-M6" ra cả "OC-M60"), còn tra mã phải khớp tuyệt đối.
    Trả cả vật tư đã ngừng dùng để tra chứng từ cũ; nơi nhập xuất tự chặn vật tư ngừng dùng.
    """
    value = value.strip()
    row = conn.execute("SELECT * FROM items WHERE code = ? OR barcode = ?", (value.upper(), value)).fetchone()
    if row is None:
        raise HTTPException(404, f"Không có vật tư mang mã hoặc mã vạch '{value}'")
    return _row_to_item(row)


@app.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Vật tư không tồn tại")
    return _row_to_item(row)


def _find_same(conn: sqlite3.Connection, name: str, unit: str, barcode: Optional[str]):
    """Vật tư đã có trùng mã vạch (kể cả đã ngừng dùng), hoặc trùng tên + đơn vị (chỉ vật tư đang dùng)."""
    if barcode:
        row = conn.execute("SELECT * FROM items WHERE barcode = ?", (barcode,)).fetchone()
        if row is not None:
            return row, "barcode"
    row = conn.execute("SELECT * FROM items WHERE name_key = ? AND active = 1 ORDER BY id LIMIT 1",
                       (name_key(name, unit),)).fetchone()
    return (row, "name") if row is not None else (None, "")


def _insert_item(conn: sqlite3.Connection, item) -> dict:
    """Thêm vật tư. Không có mã thì cấp mã theo nhóm, trong cùng giao dịch ghi để hai người không lấy trùng số."""
    conn.execute("BEGIN IMMEDIATE")
    code = getattr(item, "code", None) or next_item_code(conn, code_prefix(item.name, item.category))
    try:
        cur = conn.execute(
            "INSERT INTO items (code, name, unit, category, min_stock, unit_price, barcode, track_lot, name_key, vat_rate, vat_reducible) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (code, item.name, item.unit, item.category, item.min_stock, item.unit_price, item.barcode,
             int(item.track_lot), name_key(item.name, item.unit), 10 if item.vat_rate is None else item.vat_rate,
             1 if item.vat_reducible is None else int(item.vat_reducible)),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, _conflict_detail(conn, item, code))
    return get_item(cur.lastrowid, conn)


@app.post("/items", response_model=ItemOut, status_code=201)
def create_item(item: ItemIn, conn: sqlite3.Connection = Depends(get_conn)):
    same, by = _find_same(conn, item.name, item.unit, item.barcode)
    if same is not None and by == "name":
        raise HTTPException(409, f"Vật tư '{same['name']}' ({same['unit']}) đã có mã {same['code']}, không tạo mã thứ hai")
    return _insert_item(conn, item)


@app.post("/items/resolve")
def resolve_item(item: NewItemIn, response: Response, conn: sqlite3.Connection = Depends(get_conn)):
    """Dùng khi lập đơn mua: có rồi thì trả vật tư cũ (200), chưa có thì tạo mới với mã tự sinh (201).

    Khớp theo mã vạch trước, sau đó theo tên + đơn vị đã bỏ dấu. Nhờ vậy gõ "xi mang pcb 30" hay
    "Xi măng PCB30" đều ra cùng một mã, không sinh mã trùng cho một món hàng.
    """
    same, by = _find_same(conn, item.name, item.unit, item.barcode)
    if same is not None:
        if not same["active"]:
            raise HTTPException(422, f"Mã vạch {item.barcode} thuộc vật tư '{same['code']}' đã ngừng sử dụng")
        response.status_code = 200
        return {"item": _row_to_item(same), "created": False, "matched_by": by}
    response.status_code = 201
    return {"item": _insert_item(conn, item), "created": True, "matched_by": ""}


def _conflict_detail(conn: sqlite3.Connection, item, code: Optional[str] = None) -> str:
    code = code or getattr(item, "code", None)
    if item.barcode:
        owner = conn.execute("SELECT code FROM items WHERE barcode = ?", (item.barcode,)).fetchone()
        if owner is not None and owner["code"] != code:
            return f"Mã vạch {item.barcode} đã gắn với vật tư '{owner['code']}'"
    return f"Mã vật tư '{code}' đã tồn tại (kể cả vật tư đã ngừng dùng, mã không được dùng lại)"


@app.put("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: int, item: ItemIn, conn: sqlite3.Connection = Depends(get_conn)):
    current = get_item(item_id, conn)  # trả 404 nếu không có
    if item.code and item.code != current["code"]:
        # Mã đã in lên nhãn, phiếu nhập, đơn hàng. Đổi mã làm giấy tờ cũ không khớp hệ thống nữa.
        raise HTTPException(
            409,
            f"Không được đổi mã vật tư '{current['code']}'. Nếu mã tạo sai: ngừng dùng mã này và tạo vật tư mới",
        )
    try:
        conn.execute(
            "UPDATE items SET name=?, unit=?, category=?, min_stock=?, unit_price=?, barcode=?, track_lot=?, name_key=?, "
            "vat_rate=?, vat_reducible=? WHERE id=?",
            (item.name, item.unit, item.category, item.min_stock, item.unit_price, item.barcode, int(item.track_lot),
             name_key(item.name, item.unit), current["vat_rate"] if item.vat_rate is None else item.vat_rate,
             int(current["vat_reducible"] if item.vat_reducible is None else item.vat_reducible), item_id),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, _conflict_detail(conn, item, current["code"]))
    return get_item(item_id, conn)


@app.delete("/items/{item_id}", status_code=204)
def deactivate_item(item_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    # Xóa mềm: vật tư đã từng nhập/xuất vẫn cần để tra cứu lịch sử
    get_item(item_id, conn)
    conn.execute("UPDATE items SET active = 0 WHERE id = ?", (item_id,))
