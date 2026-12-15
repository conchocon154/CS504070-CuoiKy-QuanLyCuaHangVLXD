"""Cấu hình môi trường test (phiên bản 2): DB tạm, JWT_SECRET cố định, token mẫu theo vai trò,
và định tuyến HTTP nội bộ để các service gọi nhau ngay trong tiến trình test (không cần mở cổng).

Phải đặt biến môi trường TRƯỚC khi import các module service (chúng đọc env lúc import).
"""

import os
import tempfile
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest

_tmp = tempfile.mkdtemp(prefix="khovt-test-")
os.environ["CATALOG_DB"] = os.path.join(_tmp, "catalog.db")
os.environ["INVENTORY_DB"] = os.path.join(_tmp, "inventory.db")
os.environ["PURCHASING_DB"] = os.path.join(_tmp, "purchasing.db")
os.environ["SALES_DB"] = os.path.join(_tmp, "sales.db")
os.environ["AUTH_DB"] = os.path.join(_tmp, "auth.db")
os.environ["SHIPPING_DB"] = os.path.join(_tmp, "shipping.db")
os.environ.setdefault("SALES_REQUIRE_PICKING", "0")  # test cũ giao thẳng; test soạn hàng bật lại bằng monkeypatch
os.environ["JWT_SECRET"] = "test-secret-du-dai-cho-hmac-sha256-32-bytes"
os.environ["PO_APPROVAL_THRESHOLD"] = "10000000"

SECRET = os.environ["JWT_SECRET"]


def make_token(role: str, username: str = "tester", expired: bool = False) -> str:
    exp = datetime.now(timezone.utc) + (timedelta(minutes=-5) if expired else timedelta(minutes=30))
    return jwt.encode({"sub": username, "role": role, "exp": exp}, SECRET, algorithm="HS256")


def with_vat(subtotal: float, reducible: bool = True) -> int:
    """Tổng thanh toán của hàng 10% tại hôm nay: 8% đến hết 31/12/2026 nếu được giảm, sau đó 10%."""
    from datetime import date
    from common.tax import effective_rate
    return round(subtotal) + round(subtotal * effective_rate(10, reducible, date.today()) / 100)


def auth_header(role: str = "ADMIN", username: str = "tester") -> dict:
    return {"Authorization": f"Bearer {make_token(role, username)}"}


@pytest.fixture
def admin_headers():
    return auth_header("ADMIN")


class RoutedHttp:
    """Thay httpx.get/post: địa chỉ bắt đầu bằng base nào thì chuyển vào TestClient của service đó."""

    def __init__(self, routes: dict):
        self.routes = routes  # {"http://127.0.0.1:9101": TestClient(...), ...}

    def _resolve(self, url: str):
        for base, client in self.routes.items():
            if url.startswith(base):
                return client, url[len(base):]
        raise httpx.ConnectError(f"Không có tuyến cho {url}")

    def get(self, url, params=None, timeout=None, headers=None):
        client, path = self._resolve(url)
        return client.get(path, params=params, headers=headers)

    def post(self, url, json=None, timeout=None, headers=None):
        client, path = self._resolve(url)
        return client.post(path, json=json, headers=headers)


@pytest.fixture
def routed_http(monkeypatch):
    """Cài đặt có thể dùng lại: gọi `routed_http(routes)` để bật định tuyến cho một test."""

    def install(routes: dict) -> RoutedHttp:
        fake = RoutedHttp(routes)
        monkeypatch.setattr(httpx, "get", fake.get)
        monkeypatch.setattr(httpx, "post", fake.post)
        return fake

    return install


DB_MODULES = {
    "catalog_service.main": "catalog.db",
    "inventory_service.main": "inventory.db",
    "purchasing_service.main": "purchasing.db",
    "sales_service.main": "sales.db",
    "auth_service.main": "auth.db",
    "shipping_service.main": "shipping.db",
}


@pytest.fixture(autouse=True)
def fresh_dbs(monkeypatch, tmp_path):
    """Mỗi test có DB riêng (trống) để kết quả không phụ thuộc thứ tự chạy."""
    import importlib

    for module_name, filename in DB_MODULES.items():
        module = importlib.import_module(module_name)
        monkeypatch.setattr(module, "DB_PATH", str(tmp_path / filename))
    yield tmp_path
