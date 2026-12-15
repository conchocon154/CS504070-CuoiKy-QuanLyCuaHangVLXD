"""Thư viện client nhỏ để tích hợp với API gateway (phiên bản 2).

Ví dụ:
    from client.khovt_client import KhoClient
    kho = KhoClient("http://127.0.0.1:9100/api")
    kho.login("thukho", "thukho123")
    print(kho.stock())

Mọi lời gọi đều đi qua gateway và kiểm tra quyền như giao diện web.
Lỗi HTTP được chuyển thành KhoApiError kèm thông điệp tiếng Việt từ máy chủ.
"""

from __future__ import annotations

import httpx


class KhoApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"[{status}] {detail}")
        self.status = status
        self.detail = detail


class KhoClient:
    def __init__(self, base_url: str = "http://127.0.0.1:9100/api", timeout: float = 10.0):
        self.base = base_url.rstrip("/")
        self._http = httpx.Client(timeout=timeout)
        self.token: str | None = None
        self.role: str | None = None
        self.username: str | None = None

    # ---------- nền tảng ----------
    def _request(self, method: str, path: str, json: dict | None = None, params: dict | None = None):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        resp = self._http.request(method, f"{self.base}{path}", json=json, params=params, headers=headers)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except ValueError:
                detail = resp.text
            raise KhoApiError(resp.status_code, str(detail))
        return resp.json() if resp.content else None

    def login(self, username: str, password: str) -> dict:
        data = self._request("POST", "/auth/login", json={"username": username, "password": password})
        self.token = data["access_token"]
        self.role = data["role"]
        self.username = data["username"]
        return data

    def health(self) -> dict:
        return self._request("GET", "/health")

    # ---------- danh mục và kho ----------
    def items(self) -> list[dict]:
        return self._request("GET", "/catalog/items")

    def create_item(self, code: str, name: str, unit: str, category: str = "", min_stock: float = 0,
                    unit_price: float = 0, barcode: str | None = None) -> dict:
        return self._request("POST", "/catalog/items", json={
            "code": code, "name": name, "unit": unit, "category": category,
            "min_stock": min_stock, "unit_price": unit_price, "barcode": barcode,
        })

    def lookup_item(self, code_or_barcode: str) -> dict:
        """Tra đúng một vật tư theo mã vật tư hoặc mã vạch."""
        from urllib.parse import quote
        return self._request("GET", "/catalog/items/lookup/" + quote(code_or_barcode, safe=""))

    def warehouses(self) -> list[dict]:
        return self._request("GET", "/inventory/warehouses")

    def stock(self, warehouse_id: int | None = None) -> list[dict]:
        return self._request("GET", "/inventory/stock", params={"warehouse_id": warehouse_id} if warehouse_id else None)

    def low_stock(self) -> list[dict]:
        return self._request("GET", "/inventory/stock/low")

    def receive(self, warehouse_id: int, item_id: int, qty: float, reference: str = "", note: str = "", **lot) -> dict:
        """lot: lot_no, expiry_date (YYYY-MM-DD), bin, doc_no. Vật tư theo dõi lô bắt buộc lot_no và expiry_date."""
        return self._request("POST", "/inventory/movements/receive", json={
            "warehouse_id": warehouse_id, "item_id": item_id, "qty": qty, "reference": reference, "note": note, **lot})

    def issue(self, warehouse_id: int, item_id: int, qty: float, reference: str = "", note: str = "", **lot) -> dict:
        """Bỏ trống lot_no thì kho tự chọn lô theo FEFO; kết quả có danh sách lô đã lấy (lots)."""
        return self._request("POST", "/inventory/movements/issue", json={
            "warehouse_id": warehouse_id, "item_id": item_id, "qty": qty, "reference": reference, "note": note, **lot})

    def stock_lots(self, **params) -> list[dict]:
        return self._request("GET", "/inventory/stock/lots", params=params or None)

    # ---------- mua hàng ----------
    def suppliers(self) -> list[dict]:
        return self._request("GET", "/purchasing/suppliers")

    def create_supplier(self, code: str, name: str, phone: str = "", address: str = "") -> dict:
        return self._request("POST", "/purchasing/suppliers", json={"code": code, "name": name, "phone": phone, "address": address})

    def purchase_orders(self, status: str | None = None) -> list[dict]:
        return self._request("GET", "/purchasing/orders", params={"status": status} if status else None)

    def create_purchase_order(self, supplier_id: int, warehouse_id: int, lines: list[dict], note: str = "") -> dict:
        return self._request("POST", "/purchasing/orders", json={
            "supplier_id": supplier_id, "warehouse_id": warehouse_id, "note": note, "lines": lines})

    def confirm_purchase_order(self, order_id: int) -> dict:
        return self._request("POST", f"/purchasing/orders/{order_id}/confirm")

    def approve_purchase_order(self, order_id: int) -> dict:
        return self._request("POST", f"/purchasing/orders/{order_id}/approve")

    def reject_purchase_order(self, order_id: int, reason: str) -> dict:
        return self._request("POST", f"/purchasing/orders/{order_id}/reject", json={"reason": reason})

    def receive_purchase_order(self, order_id: int, lines: list[dict], delivered_by: str = "", note: str = "") -> dict:
        """Mỗi dòng: line_id, qty (đạt), tùy chọn qty_rejected + reject_reason, lot_no, expiry_date, bin."""
        return self._request("POST", f"/purchasing/orders/{order_id}/receive",
                             json={"lines": lines, "delivered_by": delivered_by, "note": note})

    def order_inspections(self, order_id: int) -> list[dict]:
        return self._request("GET", f"/purchasing/orders/{order_id}/inspections")

    # ---------- bán hàng ----------
    def customers(self) -> list[dict]:
        return self._request("GET", "/sales/customers")

    def create_customer(self, code: str, name: str, phone: str = "", address: str = "") -> dict:
        return self._request("POST", "/sales/customers", json={"code": code, "name": name, "phone": phone, "address": address})

    def sales_orders(self, status: str | None = None) -> list[dict]:
        return self._request("GET", "/sales/orders", params={"status": status} if status else None)

    def create_sales_order(self, customer_id: int, warehouse_id: int, lines: list[dict], note: str = "") -> dict:
        return self._request("POST", "/sales/orders", json={
            "customer_id": customer_id, "warehouse_id": warehouse_id, "note": note, "lines": lines})

    def submit_sales_order(self, order_id: int) -> dict:
        return self._request("POST", f"/sales/orders/{order_id}/submit")

    def ship_sales_order(self, order_id: int) -> dict:
        return self._request("POST", f"/sales/orders/{order_id}/ship")

    def cancel_sales_order(self, order_id: int) -> dict:
        return self._request("POST", f"/sales/orders/{order_id}/cancel")

    # ---------- báo cáo (ADMIN, QUAN_LY, KE_TOAN) ----------
    def report(self, name: str, **params) -> dict | list:
        return self._request("GET", f"/reporting/reports/{name}", params=params or None)

    # ---------- quản trị (ADMIN) ----------
    def roles(self) -> list[dict]:
        return self._request("GET", "/auth/roles")

    def create_user(self, username: str, password: str, role: str) -> dict:
        return self._request("POST", "/auth/users", json={"username": username, "password": password, "role": role})
