"""Auth service: đăng nhập, cấp JWT có vai trò, quản lý người dùng. Cổng 9104.

Sáu vai trò (chi tiết ở docs/02-phan-tich-chuyen-sau.md, mục 2):
- ADMIN:    quản trị hệ thống, tạo người dùng, toàn quyền
- QUAN_LY:  duyệt/từ chối đơn mua vượt hạn mức, xem báo cáo
- THU_KHO:  vật tư, kho, nhập/xuất, nhận hàng, giao đơn bán
- MUA_HANG: nhà cung cấp, tạo/xác nhận/hủy đơn mua
- BAN_HANG: khách hàng, tạo/gửi/hủy đơn bán
- KE_TOAN:  chỉ đọc báo cáo tài chính (giá trị tồn, doanh thu, lợi nhuận gộp)
"""

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Literal

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

from common.observability import install_request_id
from common.security import ALGORITHM, JWT_SECRET, ROLES, AuthError, authorize, install_guard

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("AUTH_DB", str(ROOT / "data" / "auth.db"))
JWT_TTL_MINUTES = int(os.getenv("JWT_TTL_MINUTES", "60"))

Role = Literal["ADMIN", "QUAN_LY", "THU_KHO", "MUA_HANG", "BAN_HANG", "KE_TOAN"]

ROLE_DESCRIPTIONS = {
    "ADMIN": "Quản trị hệ thống, tạo người dùng, toàn quyền",
    "QUAN_LY": "Duyệt hoặc từ chối đơn mua vượt hạn mức, xem báo cáo",
    "THU_KHO": "Vật tư, kho, nhập/xuất, nhận hàng, giao đơn bán",
    "MUA_HANG": "Nhà cung cấp, tạo/xác nhận/hủy đơn mua",
    "BAN_HANG": "Khách hàng, tạo/gửi/hủy đơn bán",
    "KE_TOAN": "Chỉ đọc báo cáo tài chính và phân tích",
}

# Tài khoản demo, mỗi vai trò một người. Mật khẩu mặc định chỉ dùng để demo nội bộ, phải đổi trước khi triển khai.
DEFAULT_USERS = [
    ("admin", "ADMIN", os.getenv("DEMO_PASSWORD_ADMIN", "admin123")),
    ("quanly", "QUAN_LY", os.getenv("DEMO_PASSWORD_QUAN_LY", "quanly123")),
    ("thukho", "THU_KHO", os.getenv("DEMO_PASSWORD_THU_KHO", "thukho123")),
    ("muahang", "MUA_HANG", os.getenv("DEMO_PASSWORD_MUA_HANG", "muahang123")),
    ("banhang", "BAN_HANG", os.getenv("DEMO_PASSWORD_BAN_HANG", "banhang123")),
    ("ketoan", "KE_TOAN", os.getenv("DEMO_PASSWORD_KE_TOAN", "ketoan123")),
]


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, _ = stored.split("$")
    return hmac.compare_digest(hash_password(password, bytes.fromhex(salt_hex)), stored)


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('ADMIN', 'QUAN_LY', 'THU_KHO', 'MUA_HANG', 'BAN_HANG', 'KE_TOAN')),
                active INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                [(u, hash_password(p), r) for u, r, p in DEFAULT_USERS],
            )


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Auth Service", version="2.1.0", lifespan=lifespan)
install_guard(app, "auth", public_paths=("/auth/login",))
install_request_id(app, "auth")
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


class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)
    role: Role


def issue_token(username: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": username, "role": role, "iat": now, "exp": now + timedelta(minutes=JWT_TTL_MINUTES)}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def current_claims(authorization: str | None = Header(default=None)) -> dict:
    try:
        return authorize(authorization)
    except AuthError as e:
        raise HTTPException(e.status, e.detail)


@app.get("/health")
def health():
    return {"service": "auth", "status": "UP"}


@app.post("/auth/login")
def login(body: LoginIn, conn: sqlite3.Connection = Depends(get_conn)):
    row = conn.execute("SELECT * FROM users WHERE username = ?", (body.username,)).fetchone()
    # Thông báo chung để không lộ tên đăng nhập nào tồn tại
    if row is None or not row["active"] or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return {
        "access_token": issue_token(row["username"], row["role"]),
        "token_type": "bearer",
        "expires_in": JWT_TTL_MINUTES * 60,
        "username": row["username"],
        "role": row["role"],
    }


@app.get("/auth/roles")
def roles():
    return [{"role": r, "description": ROLE_DESCRIPTIONS[r]} for r in ROLES]


@app.get("/auth/me")
def me(claims: dict = Depends(current_claims)):
    return {"username": claims["sub"], "role": claims["role"]}


@app.post("/auth/users", status_code=201)
def create_user(body: UserIn, _: dict = Depends(current_claims), conn: sqlite3.Connection = Depends(get_conn)):
    # Chỉ ADMIN được tạo người dùng; middleware đã kiểm tra vai trò cho thao tác ghi
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (body.username, hash_password(body.password), body.role),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Tên đăng nhập '{body.username}' đã tồn tại")
    return {"id": cur.lastrowid, "username": body.username, "role": body.role}
