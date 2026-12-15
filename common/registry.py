"""Danh bạ dịch vụ (service inventory): mô tả từng service theo cách phân lớp hướng dịch vụ.

Phân lớp theo Erl:
- utility: chức năng hạ tầng dùng chung, không chứa logic nghiệp vụ (auth, gateway)
- entity:  xoay quanh một thực thể nghiệp vụ, không phụ thuộc quy trình, tái sử dụng cao (catalog, inventory)
- task:    chứa logic của một quy trình cụ thể, điều phối các entity service (purchasing, sales, reporting)

Gateway công bố danh bạ này ở GET /api/services để client tìm được service, năng lực và phụ thuộc
(nguyên tắc khả năng khám phá - service discoverability).
"""

SERVICE_INVENTORY = {
    "auth": {
        "layer": "utility",
        "title": "Xác thực và tài khoản",
        "owns": ["users"],
        "depends_on": [],
        "capabilities": ["Đăng nhập, cấp JWT có vai trò", "Danh sách vai trò", "Tạo tài khoản"],
    },
    "catalog": {
        "layer": "entity",
        "title": "Danh mục vật tư",
        "owns": ["items"],
        "depends_on": [],
        "capabilities": ["Tra cứu vật tư", "Thêm, sửa, ngừng dùng vật tư"],
    },
    "inventory": {
        "layer": "entity",
        "title": "Kho và tồn kho",
        "owns": ["warehouses", "stock", "movements"],
        "depends_on": ["catalog"],
        "capabilities": ["Tồn theo kho", "Cảnh báo tồn thấp", "Nhập/xuất có Idempotency-Key", "Tra cứu chứng từ theo khóa"],
    },
    "purchasing": {
        "layer": "task",
        "title": "Quy trình mua hàng",
        "owns": ["suppliers", "purchase_orders", "po_lines", "receipts", "order_events"],
        "depends_on": ["catalog", "inventory"],
        "capabilities": ["Nhà cung cấp", "Lập, xác nhận, duyệt, hủy đơn mua", "Nhận hàng an toàn khi thử lại"],
    },
    "sales": {
        "layer": "task",
        "title": "Quy trình bán hàng",
        "owns": ["customers", "sales_orders", "so_lines", "order_events"],
        "depends_on": ["catalog", "inventory"],
        "capabilities": ["Khách hàng", "Lập, gửi, hủy đơn bán", "Giao hàng theo Saga có bù trừ"],
    },
    "shipping": {
        "layer": "entity",
        "title": "Vận chuyển và tra cứu vận đơn",
        "owns": ["shipments", "shipment_events"],
        "depends_on": ["sales"],
        "capabilities": ["Tự giao hoặc gửi hãng vận chuyển (mô phỏng)", "Hành trình vận đơn",
                         "Tra cứu công khai theo mã vận đơn", "Báo đơn bán khi giao xong"],
    },
    "reporting": {
        "layer": "task",
        "title": "Báo cáo và phân tích (API composition)",
        "owns": [],
        "depends_on": ["catalog", "inventory", "purchasing", "sales"],
        "capabilities": ["Tổng quan", "Giá trị tồn", "ABC", "Lợi nhuận", "Hiệu suất NCC", "Vòng quay tồn", "Việc tồn đọng"],
    },
}
