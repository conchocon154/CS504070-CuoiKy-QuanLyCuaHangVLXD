"""Kịch bản demo đầy đủ: mỗi vai trò làm một phần việc, rồi KE_TOAN đọc báo cáo.

    .venv/bin/python scripts/demo_flow.py

Chạy trên dữ liệu demo của phiên bản 2. Không chạm vào hệ thống nào khác.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from client.khovt_client import KhoApiError, KhoClient  # noqa: E402

API = os.getenv("API_BASE", "http://127.0.0.1:9100/api")
PW = lambda user: os.getenv(f"DEMO_PASSWORD_{user.upper()}", f"{user}123")  # noqa: E731


def login(username: str) -> KhoClient:
    c = KhoClient(API)
    c.login(username, PW(username))
    return c


def step(title: str) -> None:
    print(f"\n== {title}")


def main() -> None:
    step("1. MUA_HANG tạo đơn mua lớn (vượt hạn mức)")
    mh = login("muahang")
    supplier = [s for s in mh.suppliers() if s["code"] == "NCC-01"][0]
    wh = [w for w in mh.warehouses() if w["code"] == "KHO-02"][0]
    item = [i for i in mh.items() if i["code"] == "THEP-D10"][0]
    order = mh.create_purchase_order(supplier["id"], wh["id"], [{"item_id": item["id"], "qty": 30000}],
                                     note="Demo: thép cho công trình")
    pending = mh.confirm_purchase_order(order["id"])
    print(f"   {pending['code']}: {pending['status']} (tổng {pending['total']:,.0f} đ)")

    step("2. QUAN_LY duyệt đơn vượt hạn mức")
    ql = login("quanly")
    approved = ql.approve_purchase_order(order["id"])
    print(f"   {approved['code']}: {approved['status']}, người duyệt: {approved['approved_by']}")

    step("3. THU_KHO nhận hàng vào KHO-02")
    tk = login("thukho")
    received = tk.receive_purchase_order(order["id"], [{"line_id": order["lines"][0]["id"], "qty": 30000}])
    print(f"   {received['code']}: {received['status']}")

    step("4. BAN_HANG tạo và gửi đơn bán")
    bh = login("banhang")
    customer = [c for c in bh.customers() if c["code"] == "KH-02"][0]
    so = bh.create_sales_order(customer["id"], wh["id"], [
        {"item_id": item["id"], "qty": 500},
    ], note="Demo: giao cho công trình C")
    submitted = bh.submit_sales_order(so["id"])
    print(f"   {submitted['code']}: {submitted['status']}, cảnh báo tồn: {submitted.get('stock_warnings', [])}")

    step("5. THU_KHO giao hàng (xuất kho theo Saga)")
    shipped = tk.ship_sales_order(so["id"])
    print(f"   {shipped['code']}: {shipped['status']}, lợi nhuận gộp {shipped['gross_profit']:,.0f} đ")

    step("6. Thử giao quá tồn: hệ thống phải hoàn tác, không mất hàng")
    so2 = bh.create_sales_order(customer["id"], wh["id"], [
        {"item_id": item["id"], "qty": 1}, {"item_id": item["id"], "qty": 10**6},
    ])
    bh.submit_sales_order(so2["id"])
    try:
        tk.ship_sales_order(so2["id"])
    except KhoApiError as e:
        print(f"   Đã chặn đúng: {e.detail}")

    step("7. Phân quyền: BAN_HANG thử đọc báo cáo")
    try:
        bh.report("overview")
    except KhoApiError as e:
        print(f"   Bị từ chối đúng: [{e.status}] {e.detail}")

    step("8. KE_TOAN xem báo cáo")
    kt = login("ketoan")
    overview = kt.report("overview")
    print(f"   Giá trị tồn: {overview['stock_value']:,.0f} đ")
    print(f"   Doanh thu đã giao: {overview['revenue_shipped']:,.0f} đ, lợi nhuận gộp: {overview['gross_profit_shipped']:,.0f} đ")
    for row in kt.report("abc")[:3]:
        print(f"   ABC {row['class']}: {row['code']} {row['name']} ({row['share_pct']}%)")

    print("\nHoàn tất kịch bản demo.")


if __name__ == "__main__":
    main()
