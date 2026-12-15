"""Mã theo dõi yêu cầu (correlation id) xuyên suốt các service.

- Gateway sinh X-Request-ID nếu client chưa gửi, và chuyển tiếp cho service.
- Mỗi service đọc mã này, trả lại trong header phản hồi, ghi vào log và vào nhật ký nghiệp vụ.
- Khi một service gọi service khác, nó gửi kèm cùng mã (trace_headers), nên có thể lần theo
  một thao tác của người dùng qua nhiều service.
"""

import contextvars
import logging
import sqlite3
import uuid

from fastapi import FastAPI, Request

HEADER = "X-Request-ID"
_current: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")

log = logging.getLogger("khovt")
if not log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)


def current_request_id() -> str:
    return _current.get()


def trace_headers(extra: dict | None = None) -> dict:
    """Header để gửi kèm khi gọi service khác."""
    headers = dict(extra or {})
    rid = _current.get()
    if rid:
        headers[HEADER] = rid
    return headers


def install_request_id(app: FastAPI, service: str) -> None:
    """Gắn sau install_guard để middleware này nằm ngoài cùng (phản hồi 401/403 cũng có mã)."""

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = request.headers.get(HEADER) or uuid.uuid4().hex[:16]
        token = _current.set(rid)
        try:
            response = await call_next(request)
        finally:
            _current.reset(token)
        response.headers[HEADER] = rid
        if request.url.path not in ("/health", "/metrics"):
            log.info("%s rid=%s %s %s -> %s", service, rid, request.method, request.url.path, response.status_code)
        return response


def ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    """Thêm cột cho DB tạo từ phiên bản cũ (CREATE TABLE IF NOT EXISTS không tự thêm cột)."""
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
