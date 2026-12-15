"""Nạp dữ liệu DEMO cho phiên bản 2 qua API gateway. Chạy sau khi đã start_all.sh.

    .venv/bin/python scripts/seed.py

Dữ liệu là hư cấu, chỉ để trình diễn. Không kết nối tới hệ thống kho nào khác.
Chạy lại nhiều lần vẫn an toàn: dữ liệu đã có (409) sẽ được bỏ qua.
"""

import os
from datetime import date, timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from client.khovt_client import KhoApiError, KhoClient  # noqa: E402

API = os.getenv("API_BASE", "http://127.0.0.1:9100/api")
ADMIN_PASSWORD = os.getenv("DEMO_PASSWORD_ADMIN", "admin123")

ITEMS = [
    ("XM-PCB40", "Xi măng PCB40 (demo)", "bao", "Vật liệu xây", 20, 95000),
    ("THEP-D10", "Thép cuộn phi 10 (demo)", "kg", "Thép", 500, 18500),
    ("CAT-VANG", "Cát vàng (demo)", "m3", "Cát đá", 5, 350000),
    ("DAY-CV25", "Dây điện 2.5mm (demo)", "m", "Điện", 100, 9500),
    ("ONG-PVC27", "Ống nhựa PVC phi 27 (demo)", "m", "Điện nước", 50, 12000),
    ("OC-M6", "Ốc vít M6 (demo)", "cái", "Ốc vít", 200, 800),
]
WAREHOUSES = [
    ("KHO-01", "Kho chính (demo)", "Địa điểm demo 1"),
    ("KHO-02", "Kho công trình (demo)", "Địa điểm demo 2"),
]
SUPPLIERS = [
    ("NCC-01", "NCC vật liệu demo A", "0900000001", "Địa chỉ demo"),
    ("NCC-02", "NCC điện nước demo B", "0900000002", "Địa chỉ demo"),
]
# Mã vạch demo dải 20-29 của GS1 (mã dùng nội bộ, không trùng hàng bán lẻ thật), chữ số cuối đúng theo Mod 10
BARCODES = {"OC-M6": "2000000000015", "DAY-CV25": "2000000000022"}
# Xe mẫu cho giao hàng tự chở (loại xe theo trang Đội xe của Thuận Thành Phong; số liệu từng xe là dữ liệu mẫu)
DEMO_VEHICLES = [
    ("DEMO-DK01", "XE-DAU-KEO", "Tài xế demo 1", "Xe đầu kéo kèm sơmi rơ moóc, chở thép cây, hàng dài"),
    ("DEMO-TC01", "XE-TAI-CAU", "Tài xế demo 2", "Xe tải cẩu, tự cẩu xi măng, ống xuống công trình"),
    ("DEMO-CCD01", "XE-CAU-CD", "Tài xế demo 3", "Xe cẩu chuyên dụng, hàng nặng cần cẩu tại chỗ"),
    ("DEMO-BEN01", "XE-BEN", "Tài xế demo 4", "Xe ben, cát, đá, vật liệu rời"),
]
# Hàng có hạn dùng: nhập kho phải có số lô và hạn dùng, xuất theo FEFO
LOT_TRACKED = {"XM-PCB40"}
# Thuế GTGT 10% không được giảm còn 8% (Phụ lục I NĐ 174/2025): sản phẩm kim loại, sản phẩm khai khoáng.
# Xi măng, dây điện, ống nhựa, ốc vít thành phẩm: 10% được giảm còn 8% đến hết 31/12/2026 (mặc định của danh mục).
VAT_NOT_REDUCED = {"THEP-D10", "CAT-VANG"}
CUSTOMERS = [
    ("KH-01", "Khách lẻ demo", "0900000011", "Địa chỉ demo"),
    ("KH-02", "Công trình demo C", "0900000012", "Địa chỉ demo"),
]


def ignore_conflict(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except KhoApiError as e:
        if e.status == 409:
            return None
        raise


def main() -> None:
    kho = KhoClient(API)
    kho.login("admin", ADMIN_PASSWORD)

    for code, name, unit, cat, min_stock, price in ITEMS:
        if ignore_conflict(kho.create_item, code, name, unit, cat, min_stock, price):
            print("Vật tư:", code)
    for code, name, loc in WAREHOUSES:
        if ignore_conflict(lambda: kho._request("POST", "/inventory/warehouses", json={"code": code, "name": name, "location": loc})):
            print("Kho:", code)
    for code, name, phone, addr in SUPPLIERS:
        if ignore_conflict(kho.create_supplier, code, name, phone, addr):
            print("NCC:", code)
    for code, name, phone, addr in CUSTOMERS:
        if ignore_conflict(kho.create_customer, code, name, phone, addr):
            print("Khách hàng:", code)

    items = {i["code"]: i for i in kho.items()}
    for code, barcode in BARCODES.items():
        item = items.get(code)
        if item and not item.get("barcode"):
            body = {k: item[k] for k in ("code", "name", "unit", "category", "min_stock", "unit_price")}
            kho._request("PUT", f"/catalog/items/{item['id']}", json={**body, "barcode": barcode})
            print("Mã vạch:", code, barcode)
    for code in LOT_TRACKED:
        item = items.get(code)
        if item and not item.get("track_lot"):
            body = {k: item[k] for k in ("code", "name", "unit", "category", "min_stock", "unit_price", "barcode")}
            kho._request("PUT", f"/catalog/items/{item['id']}", json={**body, "track_lot": True})
            print("Theo dõi lô:", code)
    for code in VAT_NOT_REDUCED:
        item = items.get(code)
        if item and item.get("vat_reducible", True):
            body = {k: item[k] for k in ("code", "name", "unit", "category", "min_stock", "unit_price", "barcode", "track_lot")}
            kho._request("PUT", f"/catalog/items/{item['id']}", json={**body, "vat_rate": 10, "vat_reducible": False})
            print("Thuế GTGT 10%, không giảm:", code)
    warehouses = {w["code"]: w for w in kho.warehouses()}
    suppliers = {s["code"]: s for s in kho.suppliers()}
    customers = {c["code"]: c for c in kho.customers()}
    wh = warehouses["KHO-01"]["id"]

    # Tồn đầu kỳ (chỉ khi kho còn trống)
    if not kho.stock():
        for code, qty in {"XM-PCB40": 12, "THEP-D10": 800, "DAY-CV25": 300, "OC-M6": 150, "ONG-PVC27": 40}.items():
            lot = {"lot_no": "DK-2026", "expiry_date": (date.today() + timedelta(days=60)).isoformat(), "bin": "A-01-01"} \
                if code in LOT_TRACKED else {}
            kho.receive(wh, items[code]["id"], qty, reference="TON-DAU-KY", note="Số dư đầu kỳ (demo)", **lot)
        print("Đã nạp tồn đầu kỳ cho KHO-01")

    # Một đơn mua nhỏ đã duyệt (ORDERED) để demo nhận hàng
    if not kho.purchase_orders():
        order = kho.create_purchase_order(suppliers["NCC-01"]["id"], wh, [
            {"item_id": items["XM-PCB40"]["id"], "qty": 50},
            {"item_id": items["CAT-VANG"]["id"], "qty": 10},
        ], note="Đơn mẫu nhỏ")
        kho.confirm_purchase_order(order["id"])
        print("Đã tạo đơn mua nhỏ", order["code"])

        # Một đơn mua lớn để demo luồng duyệt của QUAN_LY
        big = kho.create_purchase_order(suppliers["NCC-02"]["id"], wh, [
            {"item_id": items["DAY-CV25"]["id"], "qty": 2000},
        ], note="Đơn mẫu lớn, chờ duyệt")
        kho.confirm_purchase_order(big["id"])
        print("Đã tạo đơn mua lớn", big["code"], "(chờ QUAN_LY duyệt)")

    # Một đơn bán mẫu đã gửi, chờ thủ kho giao
    if not kho.sales_orders():
        so = kho.create_sales_order(customers["KH-01"]["id"], wh, [
            {"item_id": items["OC-M6"]["id"], "qty": 20},
        ], note="Đơn bán mẫu")
        kho.submit_sales_order(so["id"])
        print("Đã tạo đơn bán mẫu", so["code"], "(chờ giao)")

    # Xe tự giao: loại xe theo trang Đội xe của Thuận Thành Phong (https://thuanthanhphong.com/doi-xe/).
    # Trang không ghi biển số, tải trọng từng xe, tài xế: các xe dưới đây là dữ liệu mẫu, mã DEMO-..., không có biển số thật.
    have = {v["code"] for v in kho._request("GET", "/shipping/vehicles")}
    for code, type_code, driver, note in DEMO_VEHICLES:
        if code not in have:
            kho._request("POST", "/shipping/vehicles", json={"code": code, "type_code": type_code, "driver_name": driver,
                                                             "note": note})
            print("Xe:", code)

    print("Xong. Tài khoản demo: admin, quanly, thukho, muahang, banhang, ketoan.")


if __name__ == "__main__":
    main()
