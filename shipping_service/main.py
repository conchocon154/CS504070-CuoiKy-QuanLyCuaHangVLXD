"""Shipping service: vận chuyển và tra cứu vận đơn. Cổng 9107. Lớp entity, sở hữu shipments, shipment_events, vehicles.

Hai cách giao:
- SELF (tự giao): xe của mình. Loại xe lấy theo trang Đội xe của Cty TNHH Cơ khí Vận tải Thuận Thành Phong
  (https://thuanthanhphong.com/doi-xe/): xe đầu kéo kèm sơmi rơ moóc, xe tải cẩu, xe cẩu chuyên dụng, xe ben.
  Trang không ghi biển số, tải trọng từng xe, nên xe cụ thể trong demo mang mã DEMO-..., là dữ liệu mẫu.
- SIM (hãng vận chuyển mô phỏng): cấp mã vận đơn, đi qua các bước như hãng thật để demo khi chưa có tài khoản
  sandbox. GHN có môi trường staging thật (dev-online-gateway.ghn.vn, tài khoản riêng ở 5sao.ghn.dev); khi có token
  thì thêm bộ chuyển đổi cùng giao diện với SIM.

Trạng thái: CREATED → PICKED_UP → IN_TRANSIT → OUT_FOR_DELIVERY → DELIVERED | FAILED; FAILED → OUT_FOR_DELIVERY | RETURNED.
Tự giao bỏ qua PICKED_UP, IN_TRANSIT. Khi DELIVERED, shipping báo sales (POST /orders/{id}/deliver) bằng token dịch vụ.
Tra cứu công khai GET /track/{mã}: không cần đăng nhập, che bớt tên và số điện thoại người nhận, không trả địa chỉ.

Chống giao nhầm (bản 2.5):
- Mỗi kiện một nhãn <mã vận đơn>-K<i> có QR. Quét đủ nhãn lên xe (hoặc bàn giao hãng) mới xuất phát được;
  quét nhãn của vận đơn khác thì báo ngay kiện đó thuộc đơn nào.
- Báo giao thành công phải có mã nhận hàng 6 số khách đọc; shipping hỏi sales kiểm mã (mã chỉ nằm bên sales).
- Hoàn về kho: shipping báo sales nhập lại đúng lô đã xuất (POST /orders/{id}/return, token dịch vụ).
"""

import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Literal, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, ConfigDict, Field

from common.codes import MasterCode, next_doc_number
from html import escape

import segno

from common.observability import current_request_id, ensure_column, install_request_id, trace_headers
from common.printing import money, money_words, page, qty, signatures
from common.security import AuthError, authorize, install_guard, service_token

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("SHIPPING_DB", str(ROOT / "data" / "shipping.db"))
SALES_URL = os.getenv("SALES_URL", "http://127.0.0.1:9105")

TTP_FLEET_URL = "https://thuanthanhphong.com/doi-xe/"
# Loại xe chở hàng theo trang Đội xe của Thuận Thành Phong (đọc ngày 02/12/2026). Chỉ ghi điều trang có nói.
VEHICLE_TYPES = [
    ("XE-DAU-KEO", "Xe đầu kéo kèm sơmi rơ moóc", "Trang không ghi tải trọng; dùng cho hàng dài, hàng nặng, chở thép, container"),
    ("XE-TAI-CAU", "Xe tải cẩu", "Nhóm xe cẩu 5–80 tấn theo trang; tự cẩu hàng lên xuống tại công trình"),
    ("XE-CAU-CD", "Xe cẩu chuyên dụng", "Trang có ảnh xe cẩu chuyên dụng 80 tấn; dùng khi cần cẩu nặng tại chỗ giao"),
    ("XE-BEN", "Xe ben", "Trang không ghi tải trọng; hợp với cát, đá, vật liệu rời"),
]

STATUS_TEXT = {
    "CREATED": "Đã tạo vận đơn", "PICKED_UP": "Đã lấy hàng", "IN_TRANSIT": "Đang trung chuyển",
    "OUT_FOR_DELIVERY": "Đang giao", "DELIVERED": "Giao thành công", "FAILED": "Giao không thành công",
    "RETURNED": "Đã hoàn hàng về kho",
}
NEXT = {
    "SIM": {"CREATED": ["PICKED_UP"], "PICKED_UP": ["IN_TRANSIT"], "IN_TRANSIT": ["OUT_FOR_DELIVERY"],
            "OUT_FOR_DELIVERY": ["DELIVERED", "FAILED"], "FAILED": ["OUT_FOR_DELIVERY", "RETURNED"]},
    "SELF": {"CREATED": ["OUT_FOR_DELIVERY"], "OUT_FOR_DELIVERY": ["DELIVERED", "FAILED"],
             "FAILED": ["OUT_FOR_DELIVERY", "RETURNED"]},
}
SIM_PLACE = {"PICKED_UP": "Kho gửi hàng", "IN_TRANSIT": "Bưu cục trung chuyển (mô phỏng)",
             "OUT_FOR_DELIVERY": "Bưu tá đang đi giao (mô phỏng)", "DELIVERED": "Địa chỉ người nhận",
             "FAILED": "Địa chỉ người nhận", "RETURNED": "Kho gửi hàng"}


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS vehicle_types (
                code TEXT PRIMARY KEY, name TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS vehicles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                type_code TEXT NOT NULL,
                plate TEXT NOT NULL DEFAULT '',
                payload_tons REAL,
                driver_name TEXT NOT NULL DEFAULT '',
                driver_phone TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS shipments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                tracking_no TEXT NOT NULL UNIQUE,
                order_id INTEGER NOT NULL,
                order_code TEXT NOT NULL,
                method TEXT NOT NULL CHECK (method IN ('SELF', 'SIM')),
                carrier TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                receiver_name TEXT NOT NULL DEFAULT '',
                receiver_phone TEXT NOT NULL DEFAULT '',
                address TEXT NOT NULL DEFAULT '',
                cod_amount REAL NOT NULL DEFAULT 0,
                vehicle_code TEXT NOT NULL DEFAULT '',
                driver_name TEXT NOT NULL DEFAULT '',
                driver_phone TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                received_by TEXT NOT NULL DEFAULT '',
                sales_synced INTEGER NOT NULL DEFAULT 0,
                created_by TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            CREATE TABLE IF NOT EXISTS shipment_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shipment_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                place TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                actor TEXT NOT NULL DEFAULT '',
                request_id TEXT NOT NULL DEFAULT '',
                at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            """
        )
        conn.execute("""CREATE TABLE IF NOT EXISTS shipment_packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, shipment_id INTEGER NOT NULL, seq INTEGER NOT NULL,
            label TEXT NOT NULL UNIQUE, loaded_by TEXT NOT NULL DEFAULT '', loaded_at TEXT)""")
        ensure_column(conn, "shipments", "packages", "INTEGER NOT NULL DEFAULT 1")
        for code, name, note in VEHICLE_TYPES:
            conn.execute("INSERT OR IGNORE INTO vehicle_types (code, name, note, source) VALUES (?, ?, ?, ?)",
                         (code, name, note, TTP_FLEET_URL))


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Shipping Service", version="2.5.0", lifespan=lifespan)
install_guard(app, "shipping")
install_request_id(app, "shipping")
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


class VehicleIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: MasterCode = Field(min_length=1, max_length=30)
    type_code: str = Field(min_length=1, max_length=30)
    plate: str = Field(default="", max_length=20)
    payload_tons: Optional[float] = Field(default=None, gt=0)
    driver_name: str = Field(default="", max_length=100)
    driver_phone: str = Field(default="", max_length=20)
    note: str = Field(default="", max_length=200)


class ShipmentIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    order_id: int
    order_code: str = Field(min_length=1, max_length=40)
    method: Literal["SELF", "SIM"] = "SELF"
    receiver_name: str = Field(default="", max_length=200)
    receiver_phone: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=300)
    cod_amount: float = Field(default=0, ge=0, description="Tiền thu hộ khi giao (0 = không thu hộ)")
    vehicle_code: str = Field(default="", max_length=30, description="Tự giao: mã xe")
    note: str = Field(default="", max_length=300)
    packages: int = Field(default=1, ge=1, le=999, description="Số kiện, mỗi kiện một nhãn QR")


class ScanLabelIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    label: str = Field(min_length=3, max_length=60, description="Nội dung QR trên nhãn kiện")


class StatusIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    status: Literal["OUT_FOR_DELIVERY", "DELIVERED", "FAILED", "RETURNED"]
    note: str = Field(default="", max_length=300)
    received_by: str = Field(default="", max_length=200)
    delivery_code: str = Field(default="", max_length=10, description="Mã nhận hàng khách đọc (bắt buộc khi Đã giao)")


class SimulateIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    outcome: Literal["next", "fail", "return"] = "next"
    delivery_code: str = Field(default="", max_length=10, description="Bước giao thành công: mã khách đọc cho bưu tá")


@app.get("/health")
def health():
    return {"service": "shipping", "status": "UP"}


# ---------- Xe ----------

@app.get("/vehicle-types")
def list_vehicle_types(conn: sqlite3.Connection = Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM vehicle_types ORDER BY code")]


@app.get("/vehicles")
def list_vehicles(conn: sqlite3.Connection = Depends(get_conn)):
    rows = conn.execute("SELECT v.*, t.name AS type_name FROM vehicles v LEFT JOIN vehicle_types t ON t.code = v.type_code "
                        "WHERE v.active = 1 ORDER BY v.code").fetchall()
    return [dict(r) for r in rows]


@app.post("/vehicles", status_code=201)
def create_vehicle(body: VehicleIn, conn: sqlite3.Connection = Depends(get_conn)):
    if conn.execute("SELECT 1 FROM vehicle_types WHERE code = ?", (body.type_code,)).fetchone() is None:
        raise HTTPException(422, f"Không có loại xe '{body.type_code}'")
    try:
        cur = conn.execute("INSERT INTO vehicles (code, type_code, plate, payload_tons, driver_name, driver_phone, note) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)", (body.code, body.type_code, body.plate, body.payload_tons,
                                                            body.driver_name, body.driver_phone, body.note))
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Mã xe '{body.code}' đã có")
    return dict(conn.execute("SELECT * FROM vehicles WHERE id = ?", (cur.lastrowid,)).fetchone())


# ---------- Vận đơn ----------

def _event(conn, shipment_id: int, status: str, actor: str, note: str = "", place: str = "") -> None:
    conn.execute("INSERT INTO shipment_events (shipment_id, status, place, note, actor, request_id) VALUES (?, ?, ?, ?, ?, ?)",
                 (shipment_id, status, place, note, actor, current_request_id()))


def _load(conn, tracking_no: str) -> dict:
    row = conn.execute("SELECT * FROM shipments WHERE tracking_no = ? OR code = ?", (tracking_no.upper(), tracking_no.upper())).fetchone()
    if row is None:
        raise HTTPException(404, f"Không có vận đơn {tracking_no}")
    s = dict(row)
    s["status_text"] = STATUS_TEXT[s["status"]]
    s["events"] = [dict(e) | {"status_text": STATUS_TEXT[e["status"]]} for e in
                   conn.execute("SELECT status, place, note, actor, at FROM shipment_events WHERE shipment_id = ? ORDER BY id", (s["id"],))]
    s["next_allowed"] = NEXT[s["method"]].get(s["status"], [])
    s["package_list"] = [dict(p) for p in conn.execute(
        "SELECT seq, label, loaded_by, loaded_at FROM shipment_packages WHERE shipment_id = ? ORDER BY seq", (s["id"],))]
    s["loaded"] = sum(1 for p in s["package_list"] if p["loaded_at"])
    s["all_loaded"] = s["loaded"] == len(s["package_list"])
    return s


def _call_sales(path: str, body: dict) -> httpx.Response | None:
    """Gọi sales không có người dùng đứng sau (hãng vận chuyển báo về) nên dùng token dịch vụ ngắn hạn."""
    headers = trace_headers({"Authorization": "Bearer " + service_token("shipping")})
    try:
        return httpx.post(f"{SALES_URL}{path}", json=body, headers=headers, timeout=5.0)
    except httpx.HTTPError:
        return None


def _notify_sales(shipment: dict) -> bool:
    """Báo đơn bán: DELIVERED thì xác nhận đã giao; RETURNED thì nhập lại kho đúng lô đã xuất."""
    if shipment["status"] == "RETURNED":
        last_fail = next((e["note"] for e in reversed(shipment["events"]) if e["status"] == "FAILED"), "")
        resp = _call_sales(f"/orders/{shipment['order_id']}/return",
                           {"reason": f"Vận đơn {shipment['tracking_no']} hoàn về" + (f": {last_fail}" if last_fail else "")})
        return resp is not None and resp.status_code == 200
    resp = _call_sales(f"/orders/{shipment['order_id']}/deliver",
                       {"received_by": shipment["received_by"] or shipment["receiver_name"] or "Người nhận",
                        "note": f"Vận đơn {shipment['tracking_no']}"})
    return resp is not None and resp.status_code in (200, 409)  # 409: đơn đã được xác nhận giao trước đó


def _check_code(s: dict, code: str) -> None:
    """Mã nhận hàng chỉ nằm bên sales: hỏi sales, sai thì không cho báo đã giao."""
    if not code:
        raise HTTPException(422, "Giao thành công: nhập mã nhận hàng 6 số khách đọc")
    resp = _call_sales(f"/orders/{s['order_id']}/delivery-code/check", {"delivery_code": code, "received_by": "-"})
    if resp is None or resp.status_code >= 500:
        raise HTTPException(503, "Chưa kiểm được mã nhận hàng (dịch vụ bán hàng không phản hồi), chưa giao")
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, resp.json().get("detail", "Sai mã nhận hàng"))


def _move(conn, s: dict, status: str, actor: str, note: str = "", received_by: str = "", delivery_code: str = "") -> dict:
    if status not in NEXT[s["method"]].get(s["status"], []):
        raise HTTPException(409, f"Vận đơn {s['tracking_no']} đang '{STATUS_TEXT[s['status']]}', không chuyển sang "
                                 f"'{STATUS_TEXT[status]}' được")
    if status == "DELIVERED" and s["method"] == "SELF" and not received_by:
        raise HTTPException(422, "Tự giao: phải ghi họ tên người nhận hàng")
    if status == "FAILED" and not note:
        raise HTTPException(422, "Giao không thành công: phải ghi lý do")
    if s["status"] == "CREATED" and not s["all_loaded"]:
        missing = ", ".join(p["label"] for p in s["package_list"] if not p["loaded_at"])
        raise HTTPException(409, f"Còn {len(s['package_list']) - s['loaded']} kiện chưa quét lên xe: {missing}")
    if status == "DELIVERED":
        _check_code(s, delivery_code)
    conn.execute("UPDATE shipments SET status = ?, received_by = CASE WHEN ? <> '' THEN ? ELSE received_by END WHERE id = ?",
                 (status, received_by, received_by, s["id"]))
    place = SIM_PLACE.get(status, "") if s["method"] == "SIM" else (s["vehicle_code"] and f"Xe {s['vehicle_code']}")
    _event(conn, s["id"], status, actor, note or (f"Người nhận: {received_by}" if received_by else ""), place or "")
    conn.commit()
    s = _load(conn, s["tracking_no"])
    if status in ("DELIVERED", "RETURNED"):
        synced = _notify_sales(s)
        conn.execute("UPDATE shipments SET sales_synced = ? WHERE id = ?", (int(synced), s["id"]))
        if not synced:
            _event(conn, s["id"], status, "shipping", "Chưa báo được đơn bán" + (" (chưa nhập lại kho)" if status == "RETURNED" else "")
                   + ", bấm Đồng bộ để thử lại")
        conn.commit()
        s = _load(conn, s["tracking_no"])
    return s


@app.post("/shipments", status_code=201)
def create_shipment(body: ShipmentIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Tạo vận đơn cho một đơn bán đã xuất kho. Mỗi đơn bán chỉ một vận đơn còn hiệu lực."""
    old = conn.execute("SELECT tracking_no FROM shipments WHERE order_id = ? AND status <> 'RETURNED'", (body.order_id,)).fetchone()
    if old is not None:
        return _load(conn, old["tracking_no"]) | {"existing": True}
    vehicle = None
    if body.method == "SELF":
        vehicle = conn.execute("SELECT v.*, t.name AS type_name FROM vehicles v JOIN vehicle_types t ON t.code = v.type_code "
                               "WHERE v.code = ? AND v.active = 1", (body.vehicle_code.upper(),)).fetchone()
        if vehicle is None:
            raise HTTPException(422, "Tự giao: chọn xe" if not body.vehicle_code else f"Không có xe '{body.vehicle_code}'")
    code = next_doc_number(conn, "VD")
    tracking = ("TG" + code.replace("VD-", "").replace("-", "")) if body.method == "SELF" \
        else "SIM" + "".join(secrets.choice("0123456789") for _ in range(9))
    carrier = f"Tự giao · {vehicle['type_name']} {vehicle['code']}" if vehicle else "Hãng vận chuyển mô phỏng"
    cur = conn.execute(
        "INSERT INTO shipments (code, tracking_no, order_id, order_code, method, carrier, status, receiver_name, receiver_phone, "
        "address, cod_amount, vehicle_code, driver_name, driver_phone, note, created_by, packages) "
        "VALUES (?, ?, ?, ?, ?, ?, 'CREATED', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (code, tracking, body.order_id, body.order_code, body.method, carrier, body.receiver_name, body.receiver_phone,
         body.address, body.cod_amount, vehicle["code"] if vehicle else "", vehicle["driver_name"] if vehicle else "",
         vehicle["driver_phone"] if vehicle else "", body.note, actor, body.packages),
    )
    for i in range(1, body.packages + 1):
        conn.execute("INSERT INTO shipment_packages (shipment_id, seq, label) VALUES (?, ?, ?)", (cur.lastrowid, i, f"{tracking}-K{i}"))
    _event(conn, cur.lastrowid, "CREATED", actor, f"Đơn bán {body.order_code}, {body.packages} kiện", "Kho gửi hàng")
    return _load(conn, tracking) | {"existing": False}


@app.get("/shipments")
def list_shipments(order_id: Optional[int] = None, conn: sqlite3.Connection = Depends(get_conn)):
    sql, params = "SELECT tracking_no FROM shipments", []
    if order_id is not None:
        sql += " WHERE order_id = ?"
        params.append(order_id)
    return [_load(conn, r["tracking_no"]) for r in conn.execute(sql + " ORDER BY id DESC", params).fetchall()]


@app.get("/shipments/{tracking_no}")
def get_shipment(tracking_no: str, conn: sqlite3.Connection = Depends(get_conn)):
    return _load(conn, tracking_no)


@app.post("/shipments/{tracking_no}/status")
def update_status(tracking_no: str, body: StatusIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Tự giao: tài xế, thủ kho cập nhật đang giao, đã giao (ghi người nhận), không thành công (ghi lý do), hoàn về kho."""
    s = _load(conn, tracking_no)
    if s["method"] != "SELF":
        raise HTTPException(409, "Vận đơn gửi hãng: trạng thái do hãng cập nhật (demo: dùng nút Mô phỏng)")
    return _move(conn, s, body.status, actor, body.note, body.received_by, body.delivery_code)


@app.post("/shipments/{tracking_no}/simulate")
def simulate(tracking_no: str, body: SimulateIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Đóng vai hãng vận chuyển: đi tiếp một bước hành trình, hoặc báo giao không thành công khi đang giao."""
    s = _load(conn, tracking_no)
    if s["method"] != "SIM":
        raise HTTPException(409, "Chỉ vận đơn của hãng mô phỏng mới dùng được bước mô phỏng")
    allowed = s["next_allowed"]
    if not allowed:
        raise HTTPException(409, f"Vận đơn đã kết thúc: {s['status_text']}")
    if body.outcome == "fail":
        if "FAILED" not in allowed:
            raise HTTPException(409, "Chỉ báo không thành công được khi đang giao")
        return _move(conn, s, "FAILED", "hang-mo-phong", "Không liên lạc được người nhận (mô phỏng)")
    if body.outcome == "return":
        if "RETURNED" not in allowed:
            raise HTTPException(409, "Chỉ hoàn về kho được sau khi giao không thành công")
        return _move(conn, s, "RETURNED", "hang-mo-phong", "Hãng hoàn hàng về kho gửi (mô phỏng)")
    status = allowed[0]
    return _move(conn, s, status, "hang-mo-phong", "", s["receiver_name"] if status == "DELIVERED" else "", body.delivery_code)


@app.post("/shipments/{tracking_no}/sync")
def sync_sales(tracking_no: str, conn: sqlite3.Connection = Depends(get_conn)):
    s = _load(conn, tracking_no)
    if s["status"] not in ("DELIVERED", "RETURNED"):
        raise HTTPException(409, "Chỉ đồng bộ vận đơn đã giao thành công hoặc đã hoàn về kho")
    ok = _notify_sales(s)
    conn.execute("UPDATE shipments SET sales_synced = ? WHERE id = ?", (int(ok), s["id"]))
    conn.commit()
    if not ok:
        raise HTTPException(503, "Dịch vụ bán hàng chưa phản hồi, thử lại sau")
    return _load(conn, tracking_no)


@app.post("/shipments/{tracking_no}/scan")
def scan_label(tracking_no: str, body: ScanLabelIn, actor: str = Depends(current_user), conn: sqlite3.Connection = Depends(get_conn)):
    """Quét nhãn kiện khi xếp lên xe (tự giao) hoặc bàn giao cho hãng. Nhãn của vận đơn khác bị chặn, báo rõ thuộc đơn nào."""
    s = _load(conn, tracking_no)
    if s["status"] != "CREATED":
        raise HTTPException(409, f"Vận đơn đã xuất phát ({s['status_text']}), không quét xếp hàng nữa")
    label = body.label.upper()
    pkg = conn.execute("SELECT p.*, s.tracking_no, s.order_code FROM shipment_packages p JOIN shipments s ON s.id = p.shipment_id "
                       "WHERE p.label = ?", (label,)).fetchone()
    if pkg is None:
        raise HTTPException(404, f"Nhãn {label} không phải nhãn kiện nào trong hệ thống")
    if pkg["shipment_id"] != s["id"]:
        _event(conn, s["id"], "CREATED", actor, f"Chặn kiện lạ {label} (thuộc vận đơn {pkg['tracking_no']}, đơn {pkg['order_code']})")
        conn.commit()
        raise HTTPException(409, f"KHÔNG XẾP: kiện {label} thuộc vận đơn {pkg['tracking_no']} (đơn {pkg['order_code']}), "
                                 f"không phải {s['tracking_no']} (đơn {s['order_code']})")
    if not pkg["loaded_at"]:
        conn.execute("UPDATE shipment_packages SET loaded_by = ?, loaded_at = ? WHERE id = ?",
                     (actor, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), pkg["id"]))
        s = _load(conn, tracking_no)
        if s["all_loaded"]:
            where = f"lên xe {s['vehicle_code']}" if s["method"] == "SELF" else "bàn giao hãng"
            _event(conn, s["id"], "CREATED", actor, f"Đã quét đủ {s['loaded']}/{len(s['package_list'])} kiện {where}")
    return _load(conn, tracking_no) | {"scanned": label}


LABEL_CSS = """.lbl{border:2px solid #000;width:100mm;min-height:140mm;padding:5mm;margin:0 auto 8mm;page-break-after:always;font-family:Arial,sans-serif}
.lbl .trk{font-size:20pt;font-weight:bold;letter-spacing:1px}.lbl .pk{font-size:26pt;font-weight:bold;float:right}
.lbl .qr{text-align:center;margin:3mm 0}.lbl .row{font-size:11pt;margin:1.5mm 0}
.lbl .big{font-size:14pt;font-weight:bold}.lbl .cod{border:2px solid #000;padding:2mm;font-size:14pt;font-weight:bold;text-align:center}"""


@app.get("/shipments/{tracking_no}/labels/print")
def print_labels(tracking_no: str, conn: sqlite3.Connection = Depends(get_conn)):
    """In nhãn dán kiện (khổ 100x150 mm): QR mã kiện, số thứ tự kiện, người nhận, địa chỉ, đơn bán, tiền thu hộ."""
    from fastapi.responses import HTMLResponse
    s = _load(conn, tracking_no)
    n, html = len(s["package_list"]), ""
    for p in s["package_list"]:
        code = segno.make(p["label"], error="m")
        qr = code.svg_inline(scale=max(3, 180 // code.symbol_size(border=1)[0]), border=1)  # khoảng 48 mm để quét xa
        cod = f'<div class="cod">THU HỘ {money(s["cod_amount"])} đ</div>' if s["cod_amount"] and p["seq"] == 1 else ""
        html += f"""<div class="lbl"><span class="pk">{p['seq']}/{n}</span><div class="trk">{escape(s['tracking_no'])}</div>
<div class="row">{escape(s['carrier'])}</div><div class="qr">{qr}<div>{escape(p['label'])}</div></div>
<div class="row big">Người nhận: {escape(s['receiver_name'] or '—')} · {escape(s['receiver_phone'] or '')}</div>
<div class="row">Địa chỉ: {escape(s['address'] or '—')}</div>
<div class="row">Đơn bán <b>{escape(s['order_code'])}</b> · Kiện {p['seq']} trên {n}</div>{cod}
<div class="row" style="font-size:9pt">Quét QR khi xếp lên xe. Giao xong phải có mã nhận hàng 6 số của khách.</div></div>"""
    return HTMLResponse(page(f"Nhãn kiện {s['tracking_no']}", f"<style>{LABEL_CSS}</style>{html}"))


# ---------- Phiếu giao hàng cho xe ----------

OPEN_STATUSES = ("CREATED", "OUT_FOR_DELIVERY", "FAILED")  # vận đơn còn nằm trên xe hoặc chờ giao lại


def _order_goods(order_id: int) -> dict | None:
    """Hàng đã xuất của đơn bán (tên, ĐVT, số lượng, số phiếu xuất), hỏi sales bằng token dịch vụ."""
    headers = trace_headers({"Authorization": "Bearer " + service_token("shipping")})
    try:
        resp = httpx.get(f"{SALES_URL}/orders/{order_id}/delivery-summary", headers=headers, timeout=5.0)
    except httpx.HTTPError:
        return None
    return resp.json() if resp.status_code == 200 else None


def _stop_html(i: int, s: dict) -> str:
    goods = _order_goods(s["order_id"])
    if goods:
        rows = "".join(f"<tr><td>{j}</td><td>{escape(g['name'])}</td><td>{escape(g['code'])}</td><td>{escape(g['unit'])}</td>"
                       f"<td class=n>{qty(g['qty'])}</td></tr>" for j, g in enumerate(goods["lines"], 1))
        goods_html = (f"<table><tr><th>STT</th><th>Hàng hóa</th><th>Mã</th><th>ĐVT</th><th>Số lượng</th></tr>{rows}</table>")
        docs = f"phiếu xuất {escape(goods['delivery_no'])} (02-VT, đưa khách ký) · hóa đơn {escape(goods['invoice_no'])}"
    else:
        goods_html = "<p><i>Chưa lấy được danh sách hàng từ dịch vụ bán hàng; xem phiếu xuất kho 02-VT đi kèm.</i></p>"
        docs = "phiếu xuất kho 02-VT đi kèm"
    pk = s["package_list"]
    kien = " ".join(f"&#9744; {escape(p['label'])}{' (đã quét lên xe)' if p['loaded_at'] else ''}" for p in pk)
    qr = segno.make(s["tracking_no"], error="m").svg_inline(scale=2, border=1)
    cod = (f'<div class="cod">THU HỘ {money(s["cod_amount"])} đ · {escape(money_words(s["cod_amount"]))}</div>'
           if s["cod_amount"] else "<div>Không thu tiền khi giao.</div>")
    return f"""<div class="stop"><div class="qr">{qr}</div>
<h2>Điểm {i} · Vận đơn {escape(s['tracking_no'])} · đơn bán {escape(s['order_code'])}</h2>
<p><b>Người nhận:</b> {escape(s['receiver_name'] or '—')} · <b>ĐT:</b> {escape(s['receiver_phone'] or '—')}<br>
<b>Địa chỉ giao:</b> {escape(s['address'] or '—')}<br>
Chứng từ mang theo: {docs}<br>Trạng thái lúc in: {escape(s['status_text'])}{('<br>Ghi chú: ' + escape(s['note'])) if s['note'] else ''}</p>
<p><b>{len(pk)} kiện:</b> {kien}</p>{goods_html}{cod}
<table class="kq"><tr><td style="width:50%">Giờ đến: ........ &nbsp; Giờ giao xong: ........<br>Người nhận (ký, ghi rõ họ tên):<br><br><br></td>
<td>&#9744; Không giao được. Lý do: ...........................................<br>&#9744; Hẹn giao lại ngày: ............
<br>&#9744; Chở hàng về kho</td></tr></table></div>"""


TRIP_CSS = """.stop{border:1px solid #000;padding:3mm 4mm;margin:4mm 0;page-break-inside:avoid}.stop h2{font-size:13pt;margin:0 0 2mm}
.stop .qr{float:right;text-align:center;font-size:8pt}.stop p{margin:1mm 0}.cod{border:2px solid #000;padding:2mm;font-weight:bold;margin:2mm 0}
.kq td{vertical-align:top;font-size:11pt}.head td{border:none;padding:1px 4px}"""


def _trip_sheet(shipments: list[dict], conn, title: str, number: str) -> str:
    first = shipments[0]
    v = conn.execute("SELECT v.*, t.name AS type_name FROM vehicles v LEFT JOIN vehicle_types t ON t.code = v.type_code "
                     "WHERE v.code = ?", (first["vehicle_code"],)).fetchone() if first["vehicle_code"] else None
    if v:
        who = (f"<tr><td><b>Xe:</b> {escape(v['code'])} · {escape(v['type_name'] or v['type_code'])}</td>"
               f"<td><b>Biển số:</b> {escape(v['plate'] or '................')}</td></tr>"
               f"<tr><td><b>Tài xế:</b> {escape(v['driver_name'] or '................')}</td>"
               f"<td><b>ĐT tài xế:</b> {escape(v['driver_phone'] or '................')}</td></tr>")
    else:
        who = (f"<tr><td><b>Hãng vận chuyển:</b> {escape(first['carrier'])}</td><td><b>Người nhận hàng của hãng:</b> ................</td></tr>")
    n_pk = sum(len(s["package_list"]) for s in shipments)
    n_cod = sum(s["cod_amount"] for s in shipments)
    stops = "".join(_stop_html(i, s) for i, s in enumerate(shipments, 1))
    body = f"""<style>{TRIP_CSS}</style><div class="top"><div><b>Đơn vị:</b> Cửa hàng vật liệu xây dựng (demo)<br><b>Bộ phận:</b> Kho, vận chuyển</div>
<div style="text-align:right">Số: <b>{escape(number)}</b><br>In lúc {datetime.now().strftime('%d/%m/%Y %H:%M')}</div></div>
<h1>{escape(title)}</h1>
<table class="head">{who}<tr><td><b>Số điểm giao:</b> {len(shipments)} · <b>Tổng số kiện:</b> {n_pk}</td>
<td><b>Tổng tiền thu hộ:</b> {money(n_cod) + ' đ' if n_cod else 'không'}</td></tr>
<tr><td><b>Giờ xuất bến:</b> ................</td><td><b>Giờ về kho:</b> ................</td></tr></table>
{stops}
{signatures("Thủ kho giao hàng lên xe", "Tài xế / người nhận của hãng", "Người điều phối")}
<p class="note">Quét QR trên từng nhãn kiện khi xếp lên xe; thiếu kiện hoặc nhãn của đơn khác thì hệ thống không cho xuất phát.
Tài xế không giữ mã nhận hàng: khách đọc mã 6 số khi đã nhận đủ hàng, tài xế nhập mã trên máy để báo giao xong.
Giao không được thì ghi lý do trên phiếu và báo trên hệ thống; hàng chở về kho được nhập lại đúng lô đã xuất.</p>"""
    return page(f"{title} {number}", body)


@app.get("/shipments/{tracking_no}/trip-sheet/print")
def print_trip_sheet(tracking_no: str, conn: sqlite3.Connection = Depends(get_conn)):
    """Phiếu giao hàng cho xe của một vận đơn: xe, tài xế, người nhận, địa chỉ, kiện, hàng (không giá), tiền thu hộ, ô ký nhận."""
    from fastapi.responses import HTMLResponse
    s = _load(conn, tracking_no)
    title = "PHIẾU GIAO HÀNG CHO XE" if s["method"] == "SELF" else "PHIẾU BÀN GIAO HÀNG CHO HÃNG VẬN CHUYỂN"
    return HTMLResponse(_trip_sheet([s], conn, title, s["code"]))


@app.get("/vehicles/{vehicle_code}/trip-sheet/print")
def print_vehicle_trip(vehicle_code: str, conn: sqlite3.Connection = Depends(get_conn)):
    """Bảng kê chuyến xe: mọi vận đơn tự giao của xe còn chờ giao, đang giao hoặc chờ giao lại, xếp theo thứ tự tạo."""
    from fastapi.responses import HTMLResponse
    code = vehicle_code.upper()
    if conn.execute("SELECT 1 FROM vehicles WHERE code = ?", (code,)).fetchone() is None:
        raise HTTPException(404, f"Không có xe {code}")
    rows = conn.execute(f"SELECT tracking_no FROM shipments WHERE vehicle_code = ? AND status IN ({','.join('?' * len(OPEN_STATUSES))}) "
                        "ORDER BY id", (code, *OPEN_STATUSES)).fetchall()
    if not rows:
        raise HTTPException(409, f"Xe {code} không có vận đơn nào đang chờ giao")
    shipments = [_load(conn, r["tracking_no"]) for r in rows]
    return HTMLResponse(_trip_sheet(shipments, conn, "BẢNG KÊ GIAO HÀNG THEO CHUYẾN XE",
                                    f"{code}-{datetime.now().strftime('%Y%m%d')}"))


# ---------- Tra cứu công khai ----------

def _mask_name(name: str) -> str:
    parts = name.split()
    return " ".join(p if i == len(parts) - 1 else p[0] + "." for i, p in enumerate(parts)) if parts else ""


def _mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    return digits[:3] + "****" + digits[-3:] if len(digits) >= 7 else ""


@app.get("/track/{tracking_no}")
def public_track(tracking_no: str, conn: sqlite3.Connection = Depends(get_conn)):
    """Khách tra cứu theo mã vận đơn, không cần đăng nhập. Chỉ trả hành trình; tên, số điện thoại che bớt, không trả địa chỉ."""
    s = _load(conn, tracking_no)
    return {
        "tracking_no": s["tracking_no"], "carrier": s["carrier"] if s["method"] == "SIM" else "Giao bằng xe của đơn vị bán",
        "status": s["status"], "status_text": s["status_text"],
        "receiver": _mask_name(s["receiver_name"]), "receiver_phone": _mask_phone(s["receiver_phone"]),
        "cod_amount": s["cod_amount"],
        # chỉ các mốc đổi trạng thái; ghi chú nội bộ (quét kiện, chặn kiện lạ, lỗi đồng bộ) không lộ ra ngoài
        "events": [{"status_text": e["status_text"], "place": e["place"], "at": e["at"]}
                   for i, e in enumerate(s["events"]) if i == 0 or e["status"] != s["events"][i - 1]["status"]],
    }
