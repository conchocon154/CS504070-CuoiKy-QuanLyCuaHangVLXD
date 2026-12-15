# Quản lý mã và định danh hàng hóa

Tài liệu này trả lời bốn câu hỏi hay gặp khi bảo vệ đồ án: quản lý mã thế nào, mã lưu ở đâu, làm sao biết đúng là mã đó, và làm sao biết hàng nào là hàng nào. Mỗi câu trả lời chỉ ra chỗ trong code và kiểm thử chứng minh. Cuối tài liệu là phần đối chiếu bài thuyết trình với code.

---

## 1. Trả lời ngắn

| Câu hỏi | Trả lời |
|---|---|
| Quản lý mã thế nào? | Mỗi danh mục (vật tư, kho, nhà cung cấp, khách hàng) do đúng một dịch vụ sở hữu, và chỉ dịch vụ đó cấp và kiểm tra mã. Mã được chuẩn hóa, không trùng, mã vật tư không đổi sau khi tạo và không dùng lại. Số đơn mua, đơn bán do hệ thống tự cấp liên tục theo năm. |
| Mã lưu ở đâu? | Mã vật tư và mã vạch ở `data/catalog.db`, bảng `items`. Mã kho ở `inventory.db`, mã nhà cung cấp và số đơn mua ở `purchasing.db`, mã khách hàng và số đơn bán ở `sales.db`. Các dịch vụ khác không chép mã vật tư, chỉ lưu khóa `item_id`. |
| Sao biết là mã đó? | Năm lớp kiểm tra: chuẩn hóa ký tự, ràng buộc `UNIQUE` trong cơ sở dữ liệu, cấm đổi và cấm dùng lại mã, tra mã khớp tuyệt đối (không khớp một phần), và chữ số kiểm tra của mã vạch theo GS1. Khi nhập, xuất, đặt mua, bán, dịch vụ còn hỏi lại catalog xem vật tư có tồn tại và đang dùng không. |
| Sao biết hàng nào là hàng nào? | Mỗi biến thể hàng (khác quy cách, kích cỡ, đơn vị) là một mã riêng, ví dụ `THEP-D10` và `THEP-D12`. Tồn kho tính theo cặp (kho, vật tư). Mọi lần nhập xuất có số chứng từ, nên lần ngược được từ một mã ra tồn ở từng kho, ra phiếu, ra đơn, ra nhà cung cấp hoặc khách hàng. Ngoài thực địa, nhãn mã hoặc mã vạch quét vào ô "Tra mã" sẽ ra đúng một vật tư. |

---

## 2. Ba loại định danh, mỗi loại một việc

Hệ thống không dùng một con số cho mọi việc. Có ba loại, tách nhau rõ ràng.

| Loại | Ví dụ | Ai tạo | Dùng để | Đặc điểm |
|---|---|---|---|---|
| Khóa nội bộ `id` | `5` | Cơ sở dữ liệu tự tăng | Máy tham chiếu máy: dòng đơn mua lưu `item_id = 5` | Người dùng không cần thấy. Không bao giờ đổi |
| Mã nghiệp vụ `code` | `ONG-PVC27` | Thủ kho đặt khi tạo vật tư | Người đọc, in lên nhãn, ghi lên chứng từ | Duy nhất, không đổi, không dùng lại |
| Mã vạch `barcode` | `2000000000015` | Nhà sản xuất in trên bao bì (GTIN/EAN) | Quét để tra ra vật tư | Tùy chọn. Có chữ số kiểm tra |

Tách như vậy có lý do. Nếu các dịch vụ tham chiếu nhau bằng mã chữ, thì mỗi lần mã thay đổi phải sửa dữ liệu ở bốn dịch vụ, mà các dịch vụ có cơ sở dữ liệu riêng nên không sửa cùng lúc được. Tham chiếu bằng `id` thì catalog là nơi duy nhất giữ "mã nào là hàng nào". Giao diện và báo cáo hỏi catalog để đổi `id` thành mã và tên khi hiển thị (mẫu API composition).

---

## 3. Mã lưu ở đâu

| Mã | Dịch vụ sở hữu | File và bảng | Ràng buộc | Ai được tạo |
|---|---|---|---|---|
| Mã vật tư | catalog | `data/catalog.db`, `items.code` | `UNIQUE`, chuẩn hóa, không đổi | THU_KHO |
| Mã vạch | catalog | `data/catalog.db`, `items.barcode` | `UNIQUE` khi có giá trị, đúng chữ số kiểm tra | THU_KHO |
| Mã kho | inventory | `data/inventory.db`, `warehouses.code` | `UNIQUE`, chuẩn hóa | THU_KHO |
| Mã nhà cung cấp | purchasing | `data/purchasing.db`, `suppliers.code` | `UNIQUE`, chuẩn hóa | MUA_HANG |
| Số đơn mua | purchasing | `purchase_orders.code`, bộ đếm `doc_sequences` | `UNIQUE`, hệ thống cấp | hệ thống |
| Mã khách hàng | sales | `data/sales.db`, `customers.code` | `UNIQUE`, chuẩn hóa | BAN_HANG |
| Số đơn bán | sales | `sales_orders.code`, bộ đếm `doc_sequences` | `UNIQUE`, hệ thống cấp | hệ thống |
| Số chứng từ trên phiếu kho | inventory | `movements.reference` | Ghi theo đơn (`PO-...`, `SO-...`) hoặc số phiếu thủ kho nhập; phiếu bù trừ có đuôi `-BU` | dịch vụ gọi kho |
| Khóa chống ghi trùng | inventory | `movements.idem_key` | `UNIQUE` | dịch vụ gọi kho |
| Tên đăng nhập | auth | `data/auth.db`, `users.username` | `UNIQUE` | ADMIN |

Các bảng `stock`, `movements`, `po_lines`, `so_lines` chỉ lưu `item_id`, không lưu mã vật tư. Code: `catalog_service/main.py` (hàm `init_db`), `common/codes.py`.

---

## 4. Sao biết là mã đó

### 4.1. Năm lớp kiểm tra

Lớp 1, chuẩn hóa. Hàm `normalize_code` trong `common/codes.py` bỏ khoảng trắng hai đầu, đổi chữ hoa, rồi chỉ nhận chữ không dấu, số và ba ký tự `- _ .`. Mã `ống-27`, `ONG 27`, `ONG/27` đều bị trả 422. Lý do: "ỐNG-27" và "ONG-27" nhìn gần giống nhau nhưng là hai chuỗi khác nhau. Máy quét mã vạch và bàn phím không dấu cũng không gõ ra được chữ có dấu.

Lớp 2, không trùng. Cột `code` có ràng buộc `UNIQUE` trong SQLite, nên kể cả hai người bấm lưu cùng lúc cũng chỉ một người thành công. Người còn lại nhận 409.

Lớp 3, không đổi và không dùng lại. Mã đã in lên nhãn, phiếu nhập, đơn hàng. Nếu cho đổi `THEP-D10` thành `THEP-D12`, tờ phiếu giấy cũ ghi `THEP-D10` sẽ không còn tra ra được. Nên `PUT /items/{id}` gửi mã khác mã cũ sẽ bị trả 409. Vật tư ngừng dùng chỉ bị xóa mềm, mã vẫn giữ chỗ, không ai tạo lại được mã đó cho hàng khác. Mã tạo sai thì ngừng dùng vật tư đó và tạo vật tư mới.

Lớp 4, tra khớp tuyệt đối. Ô tìm kiếm cũ dùng `LIKE`, nên gõ `OC-M6` ra cả `OC-M6` lẫn `OC-M60`. Thêm `GET /items/lookup/{giá trị}`: chỉ trả đúng một vật tư có mã hoặc mã vạch trùng khớp, không có thì 404. Trên giao diện là ô "Tra mã hoặc quét mã vạch" ở tab Vật tư, trả về mã, tên và tồn ở từng kho.

Lớp 5, chữ số kiểm tra của mã vạch. Chữ số cuối của mọi mã GTIN (EAN-8, UPC-A, EAN-13, GTIN-14) được tính từ các chữ số trước theo thuật toán Mod 10 của GS1. Hàm `normalize_gtin` tính lại và so sánh. Sai một chữ số khi gõ tay hoặc máy đọc nhầm thì bị trả 422.

Ví dụ với mã demo `2000000000015`: phần thân là `200000000001`. Đi từ phải sang trái, nhân xen kẽ 3, 1, 3, 1...: chữ số 1 nhân 3 được 3, chữ số 2 ở vị trí thứ 12 nhân 1 được 2, các số 0 không đóng góp. Tổng là 5. Số cần thêm để tròn chục là 5, đúng bằng chữ số cuối.

Cần nói rõ giới hạn: chữ số kiểm tra đúng chỉ chứng minh số được đọc hoặc gõ đúng, không chứng minh mã đã đăng ký với GS1 cho sản phẩm đó.

### 4.2. Kiểm tra khi dùng mã

Mỗi lần nhập kho, xuất kho, lập đơn mua hay đơn bán, dịch vụ nhận `item_id` và gọi `catalog GET /items/{id}`. Không có thì 404. Đã ngừng dùng thì 422. Catalog không trả lời thì 503 và không ghi gì. Giao diện không bắt người dùng gõ `id`, mà cho chọn từ danh sách hiện dạng "mã - tên".

---

## 5. Sao biết hàng nào là hàng nào

### 5.1. Trong hệ thống

Mã vật tư đặt ở mức biến thể (SKU). Thép phi 10 và thép phi 12 là hai mã. Xi măng PCB40 và PCB30 là hai mã. Cùng một hàng nhưng tính theo đơn vị khác (bao và tấn) cũng là hai mã, vì hệ thống chưa có quy đổi đơn vị.

Tồn kho lưu theo cặp (kho, vật tư) trong bảng `stock`. Mọi thay đổi tồn đều đi qua bảng `movements`, có số chứng từ, người làm và thời điểm. Nên từ một mã có thể lần ra:

1. Tra mã → biết `id`, tên, đơn vị, còn dùng hay không.
2. Xem tồn theo `item_id` → biết số lượng ở từng kho.
3. Xem lịch sử nhập xuất → mỗi dòng có số chứng từ `PO-2026-00001` hoặc `SO-2026-00003`.
4. Mở đơn → biết nhà cung cấp hoặc khách hàng, người lập, người duyệt, nhật ký sự kiện.

### 5.2. Ngoài kho thật

Hàng có mã vạch của nhà sản xuất: quét vào ô tra mã, hệ thống ra đúng vật tư. Hàng không có mã vạch (cát, đá, thép cuộn): dán nhãn mã vật tư lên kệ hoặc bao. Số đơn in trên phiếu nhập, phiếu xuất cho biết lô hàng đó đến từ đơn nào.

### 5.3. Hệ thống chưa phân biệt được

| Chưa có | Ảnh hưởng | Hướng làm |
|---|---|---|
| ~~Lô và hạn dùng~~ | **Đã làm (01/12/2026).** Vật tư có cờ `track_lot` phải nhập kèm số lô và hạn dùng; tồn chi tiết ở `stock_lots`, xuất tự chọn lô theo FEFO, không xuất lô hết hạn | Xem `docs/06-quy-trinh-nhap-kho-chuan.md` |
| Số serial | Máy bơm, thiết bị điện có bảo hành theo từng chiếc | Thêm serial cho vật tư cần theo dõi từng chiếc |
| ~~Vị trí kệ trong kho~~ | **Đã làm (01/12/2026).** Cột `bin` (dãy-kệ-ô, ví dụ `B-02-01`) ghi khi nhận hàng, lưu theo lô trong `stock_lots` | — |
| Nhiều mã vạch cho một vật tư | Cùng một loại ống mua từ hai nhà cung cấp, bao bì có hai mã EAN khác nhau, hiện chỉ gắn được một | Tách mã vạch thành bảng riêng `item_barcodes` (nhiều mã vạch → một vật tư) |
| In nhãn | Chưa in được nhãn mã vạch cho hàng không có mã vạch sẵn | Sinh nhãn Code 128 từ mã vật tư; mã vạch nội bộ dùng dải tiền tố 20–29 của GS1 |

---

## 6. Số chứng từ

Trước đây số đơn sinh ngẫu nhiên (`PO-3FA9C2B1`). Cách này có ba nhược điểm. Không đọc ra năm hay thứ tự. Không phát hiện được đơn bị xóa mất vì không có số liền nhau. Và nếu hai số ngẫu nhiên trùng nhau (hiếm nhưng có thể), ràng buộc `UNIQUE` báo lỗi và người dùng nhận lỗi 500.

Giờ số đơn có dạng `PO-2026-00001`, `SO-2026-00001`, đếm lại từ 1 mỗi năm. Bộ đếm nằm trong bảng `doc_sequences` cùng cơ sở dữ liệu với đơn, tăng bằng một câu lệnh `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`, nên hai yêu cầu đồng thời không lấy trùng số. Bộ đếm chạy trong cùng giao dịch với việc lưu đơn: tạo đơn lỗi thì số cũng hoàn tác, không bị nhảy số. Đơn cũ giữ nguyên số ngẫu nhiên đã cấp.

Phiếu nhập kho (Mẫu 01-VT) và phiếu xuất kho (Mẫu 02-VT) theo Thông tư 99/2025/TT-BTC, áp dụng từ 01/01/2026, đều có ô số phiếu. Số đơn liên tục giúp đối chiếu phiếu giấy với dữ liệu. Hệ thống chưa in phiếu theo mẫu này.

---

## 7. Đối chiếu phần trình bày với code

Bài thuyết trình nằm ở `~/QuanLyKhoVatTu-SOA/docs/print/Thuyet-trinh-quan-ly-kho-vat-tu.pdf` (phiên bản 1), nay có 16 slide. Kết quả kiểm tra:

| Nội dung trong bài | Kết luận | Ghi chú |
|---|---|---|
| Danh mục vật tư gồm mã, tên, đơn vị, nhóm, tồn tối thiểu, đơn giá; không xóa cứng | Đúng | `catalog_service/main.py`, xóa là `active = 0` |
| ERD: `ITEMS.code` là khóa duy nhất (UK); `STOCK`, `MOVEMENTS`, `PO_LINES` tham chiếu `item_id` theo logic | Đúng | Không có khóa ngoại thật giữa hai cơ sở dữ liệu khác nhau, đúng như ghi "tham chiếu (logic)" |
| Trùng mã trả 409 | Đúng với vật tư, kho, nhà cung cấp | Ở phiên bản 1, số đơn mua sinh ngẫu nhiên; nếu trùng sẽ ra 500 chứ không phải 409. Phiên bản 2 đã đổi sang số liên tục |
| Quyền ghi kiểm tra ở gateway và ở từng service | Đúng | `install_guard` ở mỗi service |
| Số kiểm thử | Đã cập nhật | Chạy lại ngày 01/12/2026: 34 passed. Sau khi sửa UC-09 thêm 2 kiểm thử, nay 36 passed; slide đã ghi 36 |
| Bài không nói quy tắc mã, mã lưu ở đâu, cách phân biệt hàng | Thiếu | Đã thêm slide "Quản lý mã và định danh hàng" (slide 8) |
| Phiên bản 1 cho phép đổi mã vật tư qua `PUT /items/{id}` | Bài không nói, nhưng là rủi ro | Nếu bị hỏi: thừa nhận, và nêu cách sửa ở phiên bản 2 (cấm đổi mã) |
| Sơ đồ use case: chỉ MUA_HANG tạo đơn mua (UC-09) | Đã sửa code cho khớp sơ đồ | Trước đây code phiên bản 1 cho THU_KHO tạo đơn mua. Nay `ROUTE_ROLES` trong `common/security.py` chặn `POST /orders` với THU_KHO ở cả gateway lẫn purchasing (403). Thủ kho vẫn xác nhận, nhận hàng, hủy đơn như tài liệu |
| Slide 3: THU_KHO chỉ có "vật tư, kho, nhập xuất, nhận hàng" | Thiếu so với tài liệu và code | Tài liệu và code phiên bản 1 cho THU_KHO quản lý nhà cung cấp, xác nhận và hủy đơn mua (UC-08, 10, 12). Đã sửa câu trên slide |

Trong tài liệu phiên bản 2 cũng có một chỗ sai đã sửa: mục 5.1 của `03-phan-tich-thiet-ke-huong-dich-vu.md` ghi mọi lỗi có dạng `{"detail": "<chuỗi>"}`. Thực tế lỗi 422 do FastAPI kiểm tra dữ liệu trả `detail` là danh sách. Đã ghi rõ trong tài liệu, và giao diện giờ ghép các thông báo thành một câu dễ đọc.

---

## 8. Thay đổi đã làm ở phiên bản 2

| File | Thay đổi |
|---|---|
| `common/codes.py` (mới) | `normalize_code`, `normalize_gtin`, `gtin_check_digit`, `next_doc_number`; kiểu `MasterCode`, `Gtin` cho Pydantic |
| `catalog_service/main.py` | Cột `barcode` (tự thêm vào cơ sở dữ liệu cũ), `GET /items/lookup/{value}`, cấm đổi mã, thông báo 409 rõ hơn, tìm kiếm theo mã vạch |
| `inventory_service`, `purchasing_service`, `sales_service` | Mã kho, nhà cung cấp, khách hàng dùng chung quy tắc; số đơn `PO-năm-số`, `SO-năm-số` |
| `gateway/static/index.html` | Ô mã vạch khi thêm vật tư, cột mã vạch, ô tra mã hoặc quét mã vạch, hiện lỗi 422 dễ đọc |
| `client/khovt_client.py` | `lookup_item()`, tham số `barcode` |
| `scripts/seed.py` | Gắn mã vạch demo dải 20–29 cho `OC-M6`, `DAY-CV25` |
| `tests/test_codes.py` (mới) | 15 kiểm thử. Toàn bộ: 93 kiểm thử đạt |

Đã chạy thật qua gateway: tra `oc-m6` và `2000000000022` ra đúng vật tư; `ỐNG 27` và mã vạch sai chữ số cuối bị 422; đổi mã `THEP-D10` bị 409; đơn mua mới nhận số `PO-2026-00001`.

---

## Nguồn tham khảo

- GS1, [cách tính chữ số kiểm tra thủ công](https://gs1.org/how-calculate-check-digit-manually) và [công cụ tính chữ số kiểm tra](https://www.gs1.org/services/check-digit-calculator).
- GS1 UK, [What is a check digit](https://gs1uk.org/knowledge-hub/standards/what-is-a-check-digit).
- BoxHero, [SKU best practices](https://www.boxhero.io/blog/sku-naming-best-practices): không dùng lại mã cũ, tránh đưa vào mã những thứ có thể đổi như giá hay nhà cung cấp.
- Supply Chain Management Review, [Identifying the right product](https://www.scmr.com/article/explainer-identifying-the-right-product/management): tranh luận mã có nghĩa và mã không nghĩa.
- Thư Viện Pháp Luật, [Mẫu 01-VT phiếu nhập kho theo Thông tư 99](https://thuvienphapluat.vn/phap-luat-nha-dat/tai-mau-01-vt-mau-phieu-nhap-kho-chuan-thong-tu-99-cua-bo-tai-chinh-10948.html), và [Mẫu 02-VT phiếu xuất kho](https://thuvienphapluat.vn/hoi-dap-phap-luat/tai-phieu-xuat-kho-mau-so-02vt-theo-thong-tu-99-ap-dung-tu-112026-o-dau-138068385.html).

Các nguồn về đặt mã SKU là blog của nhà cung cấp phần mềm, nên chỉ coi là kinh nghiệm thực hành, không phải tiêu chuẩn. Thuật toán chữ số kiểm tra lấy từ GS1, là tiêu chuẩn chính thức. Thông tin về Thông tư 99 lấy từ trang tư vấn, nên đối chiếu văn bản gốc trước khi in phiếu theo mẫu.
