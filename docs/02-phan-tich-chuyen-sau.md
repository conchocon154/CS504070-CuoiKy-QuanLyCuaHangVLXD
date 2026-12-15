# Phân tích chuyên sâu: Quản lý cửa hàng vật liệu xây dựng, phiên bản 2 (bản demo)

Tài liệu này ghi lại các quyết định thiết kế của phiên bản 2: vì sao chọn các vai trò đó, cách xử lý giao dịch qua nhiều service, cách tính các chỉ số báo cáo, và những hạn chế còn lại. Phiên bản 1 (đồ án môn học) nằm ở thư mục `QuanLyKhoVatTu-SOA` và không bị thay đổi.

---

## 1. Phạm vi và cách tách khỏi phần mềm gốc

**Mục đích.** Đây là bản mẫu để trình diễn kiến trúc, phân quyền và luồng nghiệp vụ. Không dùng để vận hành kinh doanh thật.

**Tách biệt với phần mềm đang chạy của người dùng:**

| Hạng mục | Phần mềm gốc (ứng dụng kho kim khí) | Bản demo v2 (thư mục này) |
|---|---|---|
| Thư mục mã nguồn | `~/kho-kim-khi-dien-nuoc` | `~/QuanLyKhoVatTu-v2` |
| Cơ sở dữ liệu | `kho.db` và máy chủ Docker ở `localhost:8686` | Năm file SQLite trong `data/` của thư mục này (auth, catalog, inventory, purchasing, sales) |
| Cổng mạng | 8686, 47800 | 9100–9106 |
| Dữ liệu ban đầu | Dữ liệu kinh doanh thật | Hư cấu, nạp bằng `scripts/seed.py` |
| Kết nối | Không có | Không có. Bản v2 không đọc, không ghi, không đồng bộ với hệ thống gốc |

Ràng buộc này được giữ bằng cấu hình: mọi đường dẫn DB đọc từ biến môi trường hoặc `data/` trong thư mục dự án. Không có URL nào trỏ tới cổng 8686 hay tới file `kho.db`.

**Phạm vi chức năng.** Bản v2 không sao chép toàn bộ phần mềm gốc. Các chức năng gốc như nhập hóa đơn PDF, công nợ, đồng bộ Google Sheets, in phiếu theo mẫu của cửa hàng không có trong bản này. Bản v2 tập trung vào: vật tư, kho, nhập/xuất, mua hàng có duyệt, bán hàng có giao hàng theo Saga, phân quyền theo vai trò, và báo cáo phân tích.

---

## 2. Vai trò: nghiên cứu và quyết định

### 2.1. Nghiên cứu

Tôi đối chiếu cấu trúc vai trò trong tài liệu của các hệ thống quản lý kho và chuỗi cung ứng phổ biến:

- Microsoft Dynamics 365 tách vai trò nhân viên nhận hàng với quản lý kho. Quản lý là người duyệt giao dịch và duy trì dữ liệu gốc: [Roles in warehouse management](https://docs.microsoft.com/en-us/learn/modules/configure-warehouse-management-dyn365-supply-chain-mgmt/2-roles).
- Bộ hướng dẫn vai trò của UN Umoja là ví dụ rõ nhất về phân tách nhiệm vụ. Mỗi vai trò liệt kê các vai trò khác không được gán cho cùng một người, ví dụ người rà soát chênh lệch tồn tách với người xác nhận điều chỉnh kiểm kê: [UN Umoja GDP role guides](https://umoja.un.org/sites/umoja.un.org/files/gdp_role_guides_2017_09_05.pdf).
- Hướng dẫn quyền đơn mua của Cleverence tách bốn bước: lập đơn, duyệt (lúc này cam kết chi tiền), nhận hàng (xác nhận giao), và đóng đơn. Nguyên tắc: không một người nào kiểm soát nhiều bước quan trọng: [Purchase order form access](https://www.cleverence.com/articles/for-business/purchase-order-form-access-4827/).
- Oracle có vai trò nhận hàng có thể gộp đặt hàng, nhận hàng và xử lý hóa đơn. Theo suy luận của tôi, đây là điểm cần kiểm tra về phân tách nhiệm vụ, tài liệu không nói trực tiếp điều đó: [High-Level Tasks and Roles for Receiving](https://docs.oracle.com/en/cloud/saas/supply-chain-and-manufacturing/23d/famli/high-level-tasks-and-roles-for-receiving.html).
- NetSuite tách vai trò WMS thành quản lý nhập và quản lý xuất, và cho phép tạo vai trò tùy chỉnh bằng cách sao chép một vai trò có sẵn: [Warehouse Management Roles](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_156520478173.html).

Kết luận chung của các nguồn trên: tách người tạo đơn, người duyệt, người nhận hàng và người xuất kho. Người điều chỉnh tồn cần cơ chế duyệt riêng.

Giới hạn của nghiên cứu này: các nguồn là tài liệu của nhà cung cấp phần mềm và tổ chức quốc tế, không phải khảo sát thực tế các cửa hàng vật tư ở Việt Nam. Vai trò chọn cho bản demo là suy luận từ các nguồn trên.

### 2.2. Vai trò đã triển khai

Hệ thống có sáu vai trò: `ADMIN` và năm vai trò nghiệp vụ. **ADMIN là vai trò tổng**, có mọi quyền và thêm quyền tạo tài khoản, nên không được liệt kê trong các bảng quyền dưới đây. Trong mã nguồn, ADMIN được xử lý bằng một quy tắc duy nhất (`SUPER_ROLE` trong `common/security.py`), không nằm trong bảng `POLICY`.

| Mã | Tên | Được làm | Không được làm (và lý do) |
|---|---|---|---|
| `QUAN_LY` | Quản lý | Duyệt hoặc từ chối đơn mua vượt hạn mức; xem báo cáo | Không tạo đơn, không nhận hàng, không xuất kho. Duyệt không được đi cùng việc lập đơn |
| `THU_KHO` | Thủ kho | Vật tư, kho, nhập/xuất, nhận hàng theo đơn mua, giao hàng theo đơn bán | Không lập đơn mua. Người nhận hàng không tự quyết định mua |
| `MUA_HANG` | Nhân viên mua hàng | Nhà cung cấp, lập/xác nhận/hủy đơn mua | Không nhận hàng, không duyệt đơn vượt hạn mức, không nhập kho trực tiếp |
| `BAN_HANG` | Nhân viên bán hàng | Khách hàng, lập/gửi/hủy đơn bán | Không giao hàng, không xem báo cáo. Người bán không tự xuất kho |
| `KE_TOAN` | Kế toán | Chỉ đọc báo cáo: giá trị tồn, doanh thu, lợi nhuận, phân tích | Không ghi bất kỳ dữ liệu nghiệp vụ nào |

Vai trò `QUAN_LY`, `BAN_HANG` và `KE_TOAN` là ba vai trò mới so với phiên bản 1. Mỗi vai trò thêm một điểm kiểm soát: duyệt chi tiền và đọc số liệu tài chính.

### 2.3. Vai trò đã cân nhắc nhưng chưa triển khai

| Vai trò | Lý do chưa làm |
|---|---|
| Kiểm kê viên (`KIEM_KE`) | Cần chức năng kiểm kê và điều chỉnh tồn có duyệt. Đây là việc nên làm kế tiếp, vì nó là vị trí phân tách hợp lý với thủ kho |
| Kiểm toán nội bộ (chỉ đọc có nhật ký) | Trùng nhiều với `KE_TOAN`. Nếu cần, có thể thêm vai trò chỉ đọc nhật ký `order_events` |
| Nhà cung cấp và khách hàng (cổng riêng) | Cần danh tính bên ngoài, xác minh và cách ly dữ liệu giữa các đối tác. Quá lớn cho phạm vi demo |
| Nhân viên giao hàng | Cần ứng dụng di động và theo dõi chuyến xe. Hiện giao hàng do thủ kho xác nhận |
| Tài khoản tích hợp (máy với máy) | Cần cơ chế API key và giới hạn tốc độ. Hiện đã có thư viện client để minh họa cách tích hợp qua gateway |
| Giám đốc tài chính | Trùng với `QUAN_LY` về quyền đọc và duyệt. Chỉ tách khi có quy trình chi tiền riêng |

---

## 3. Ma trận quyền và nguyên tắc phân tách nhiệm vụ

Quyền được định nghĩa một lần trong `common/security.py` (biến `POLICY`), rồi cả gateway và từng service đều dùng bảng đó. Bảng chỉ ghi vai trò nghiệp vụ; ADMIN luôn được phép. Thao tác ghi không khớp quy tắc nào thì mặc định chỉ ADMIN được làm (từ chối mặc định).

| Chức năng | QUAN_LY | THU_KHO | MUA_HANG | BAN_HANG | KE_TOAN |
|---|:-:|:-:|:-:|:-:|:-:|
| Tạo, sửa, ngừng vật tư | | ✓ | | | |
| Tạo kho, nhập/xuất kho | | ✓ | | | |
| Tạo nhà cung cấp | | | ✓ | | |
| Lập và xác nhận đơn mua | | | ✓ | | |
| Duyệt / từ chối đơn mua vượt hạn mức | ✓ | | | | |
| Nhận hàng theo đơn mua | | ✓ | | | |
| Hủy đơn mua | | | ✓ | | |
| Tạo khách hàng, lập/gửi/hủy đơn bán | | | | ✓ | |
| Giao hàng theo đơn bán (xuất kho) | | ✓ | | | |
| Xem báo cáo và phân tích | ✓ | | | | ✓ |
| Đọc danh mục, kho, đơn (không báo cáo) | ✓ | ✓ | ✓ | ✓ | ✓ |

Tạo tài khoản: chỉ ADMIN.

**Nguyên tắc phân tách được áp dụng:**

1. Người lập đơn mua không duyệt đơn đó (`MUA_HANG` không có quyền duyệt). Đơn vượt hạn mức phải có `QUAN_LY` duyệt.
2. Người nhận hàng không lập đơn mua (`THU_KHO` không có quyền lập đơn mua).
3. Người lập đơn bán không xuất kho (`BAN_HANG` không giao hàng).
4. Báo cáo tài chính không mở cho người vận hành (`THU_KHO`, `MUA_HANG`, `BAN_HANG` đều bị chặn).

**Hạn chế của ma trận:**

- Ma trận chỉ phân tách theo vai trò, chưa kiểm tra người duyệt có khác người lập theo từng đơn. Hiện `QUAN_LY` không có quyền lập đơn nên không thể tự lập rồi tự duyệt. Nếu sau này mở quyền lập đơn cho `QUAN_LY`, cần thêm kiểm tra `created_by != approved_by`.
- `ADMIN` vượt qua mọi phân tách. Đây là lựa chọn có chủ đích cho bản demo. Triển khai thật nên chỉ dùng ADMIN để quản trị tài khoản.
- Vai trò nằm trong token và không bị thu hồi trước khi hết hạn (60 phút mặc định). Nếu đổi vai trò của một người, phiên cũ vẫn có hiệu lực đến khi hết hạn. Xem mục 8.

---

## 4. Kiến trúc

```
Trình duyệt / client Python
        │
  API Gateway :9100  ── kiểm tra JWT + POLICY, phục vụ giao diện, /api/docs
        │
  ┌─────┼──────────┬──────────────┬──────────────┬─────────────┐
 auth  catalog   inventory    purchasing       sales      reporting
 :9104  :9101     :9102         :9103          :9105        :9106
 auth.db catalog.db inventory.db purchasing.db sales.db   (không có DB)
                        ▲          │  ▲            │          │
                        └──────────┘  └────────────┘          │
                       (purchasing, sales gọi inventory/catalog)
                                                   reporting gọi mọi service để đọc
```

**Thay đổi so với phiên bản 1:**

- Thêm `sales-service` (đơn bán, Saga giao hàng) và `reporting-service` (báo cáo, không có DB riêng).
- Thêm `auth` vai trò và endpoint `/auth/roles`, thêm bốn vai trò mới.
- Đơn mua có thêm trạng thái `PENDING_APPROVAL` và `REJECTED`, và có nhật ký `order_events` cho mọi thay đổi trạng thái.
- Phân quyền từ "theo service" chuyển thành "theo endpoint" (bảng `POLICY`). Trước đây `purchasing` cho cả ba vai trò ghi, bây giờ `THU_KHO` không lập được đơn mua.
- Bộ tài khoản demo mở rộng từ ba lên sáu tài khoản, mỗi vai trò một tài khoản.

---

## 5. Tính nhất quán khi giao dịch qua nhiều service

Mỗi service có DB riêng, nên không thể dùng một transaction cho toàn bộ luồng. Có hai cách xử lý trong bản này.

### 5.1. Nhận hàng theo đơn mua: commit từng dòng

`purchasing-service` gọi `inventory-service` cho từng dòng, và commit trạng thái dòng ngay sau khi kho ghi nhận thành công. Kết quả: nếu dòng 2 lỗi, dòng 1 vẫn được ghi là đã nhận. Đây là chủ ý, vì hàng đã thật sự vào kho và phải được ghi nhận. Đơn sẽ tiếp tục ở trạng thái `ORDERED` để nhận phần còn lại.

### 5.2. Giao hàng theo đơn bán: Saga với bù trừ

Giao hàng phải là tất cả hoặc không gì cả ở mức nghiệp vụ. Luồng trong `sales_service.ship_order`:

1. Đơn phải ở trạng thái `SUBMITTED`.
2. Với mỗi dòng, gọi `inventory/movements/issue` bằng token của thủ kho. Inventory kiểm tra tồn và khóa ghi (`BEGIN IMMEDIATE`), nên hai lệnh xuất đồng thời không thể cùng vượt tồn.
3. Nếu một dòng lỗi (ví dụ không đủ tồn), gọi `inventory/movements/receive` để nhập lại các dòng đã xuất trong lần này, với chứng từ `<mã đơn>-BU`.
4. Nếu bù trừ thành công: đơn giữ nguyên `SUBMITTED`, ghi sự kiện `SHIP_ROLLED_BACK`, trả 409.
5. Nếu bù trừ cũng thất bại: đơn được đánh dấu `needs_reconciliation = 1`, ghi sự kiện `COMPENSATION_FAILED`, trả 500. Đây là trạng thái cần người kiểm tra tay.
6. Nếu mọi dòng thành công: cập nhật `qty_shipped`, chuyển đơn sang `SHIPPED`, ghi sự kiện.

**Kết quả đã kiểm chứng khi chạy thật** (kịch bản `scripts/demo_flow.py`, bước 6): đơn có dòng 1 xuất được 1 cái, dòng 2 đòi 1.000.000 cái. Hệ thống trả 409 "đã hoàn tác 1 dòng", và tồn kho sau đó vẫn là 29.500 như trước khi thử (đã kiểm tra bằng API). Nhật ký ghi rõ `SHIP_ROLLED_BACK`.

### 5.3. Các trường hợp lỗi và kết quả

| Tình huống | Kết quả hiện tại | Đánh giá |
|---|---|---|
| Không đủ tồn ở dòng k | Bù trừ dòng 1..k-1, trả 409 | Đúng |
| Inventory không phản hồi giữa chừng | Coi là lỗi, bù trừ các dòng đã xuất. Nếu inventory cũng không phản hồi thì bù trừ thất bại, đơn bị đánh dấu cần đối soát | Đúng về mặt ghi nhận; cần người kiểm tra |
| Inventory đã commit nhưng phản hồi bị timeout khi giao hàng | Sales tra cứu chứng từ theo khóa idempotent (`GET /movements/by-key`). Có chứng từ thì coi là thành công và đi tiếp | Đúng, không xuất hai lần, không bù trừ thừa (đã sửa ở phiên bản 2.1) |
| Purchasing nhận hàng, inventory đã commit nhưng timeout | Phiếu nhập giữ PENDING, trả 503. Lần nhận sau gửi lại cùng khóa, kho trả chứng từ cũ thay vì nhập lần hai | Đúng (đã sửa ở phiên bản 2.1; trước đó có thể nhập hai lần) |
| Sập tiến trình sales giữa lúc xuất | Có thể còn phiếu xuất không được bù trừ, và đơn vẫn ở `SUBMITTED` | Cần đối soát. Chưa có cơ chế tự phục hồi |
| Hai đơn giao cùng lúc tranh tồn | Một đơn được, một đơn bị 409 | Đúng nhờ khóa ghi của inventory |

### 5.4. Tại sao không dùng hai pha commit

Hai pha commit (2PC) cần coordinator và các service hỗ trợ prepare/commit. Các service này dùng SQLite nên không phù hợp, và 2PC làm tăng thời gian khóa. Với quy mô demo, Saga với bù trừ đủ đảm bảo đúng nghiệp vụ và dễ giải thích.

---

## 6. Báo cáo bằng API composition

`reporting-service` không có DB riêng. Mỗi báo cáo gọi API của các service khác rồi tính toán trong bộ nhớ.

**Ưu điểm:** không sao chép dữ liệu, không có độ trễ đồng bộ, số liệu luôn là số liệu gốc.

**Nhược điểm:**

- Một báo cáo tốn nhiều lệnh gọi HTTP. Ví dụ `overview` gọi bốn service.
- Nếu một service ngừng, báo cáo cần nó trả 503. Không có bản sao để phục vụ.
- Không phù hợp với dữ liệu lớn. Inventory chỉ trả tối đa 500 chứng từ mỗi lần gọi, nên báo cáo vòng quay chỉ đúng khi số giao dịch trong kỳ dưới 500.

**Khi nào nên đổi:** khi số giao dịch vượt vài chục nghìn hoặc khi cần báo cáo chạy nhanh trong giờ làm việc, nên chuyển sang kho dữ liệu đọc (đồng bộ từ sự kiện `order_events` và `movements`).

---

## 7. Định nghĩa các chỉ số

Mọi chỉ số đều tính từ dữ liệu của các service, không lưu riêng. Các giả định được ghi rõ.

| Chỉ số | Công thức | Giả định và hạn chế |
|---|---|---|
| Giá trị tồn | Σ (tồn từng kho × giá nhập tham chiếu của vật tư) | Giá nhập tham chiếu trong catalog được coi là giá vốn. Chưa tính bình quân gia quyền theo lô nhập |
| Doanh thu đã giao | Σ (số lượng đã giao × giá bán) cho đơn `SHIPPED` | Chưa trừ thuế GTGT, chiết khấu, trả hàng |
| Giá vốn | Σ (số lượng đã giao × giá nhập chụp lúc tạo đơn) | Giá nhập được chụp khi tạo đơn, không đổi khi catalog đổi giá |
| Lợi nhuận gộp | Doanh thu − giá vốn | Chưa trừ chi phí vận hành |
| Biên lợi nhuận | Lợi nhuận gộp / doanh thu | Tính theo tháng (ngày giao) hoặc theo khách |
| Phân loại ABC | Xếp vật tư theo doanh thu giảm dần. A: lũy kế trước đó dưới 80%. B: dưới 95%. C: còn lại | Phân loại theo doanh thu, không theo số lượng hay lợi nhuận |
| Tỷ lệ nhận đủ NCC | Σ số lượng đã nhận / Σ số lượng đã đặt, chỉ đơn `ORDERED` và `RECEIVED` | Đơn đang chờ duyệt, nháp, hủy, từ chối không được tính |
| Thời gian giao trung bình | Trung bình (thời điểm nhận đủ − thời điểm tạo đơn), đơn `RECEIVED` | Đo từ lúc tạo đơn chứ không từ lúc xác nhận |
| Vòng quay tồn | Lượng xuất trong kỳ / tồn hiện tại | **Xấp xỉ.** Dùng tồn hiện tại thay cho tồn bình quân. Lượng xuất đã trừ các phiếu bù trừ `-BU` |
| Số ngày tồn | Số ngày của kỳ / vòng quay | Chỉ có nghĩa khi vòng quay lớn hơn 0 |

**Lưu ý về bù trừ:** khi giao hàng thất bại và được bù trừ, phiếu xuất và phiếu nhập bù trừ đều nằm trong lịch sử. Báo cáo vòng quay trừ lượng bù trừ ra khỏi lượng xuất, nên không bị đếm thừa. Đây là một kiểm thử hồi quy trong `tests/test_reporting.py`.

---

## 8. Bảo mật

**Đã có:**

- Mật khẩu băm PBKDF2-SHA256 với 200.000 vòng và salt ngẫu nhiên 16 byte.
- Thông báo đăng nhập sai không tiết lộ tài khoản nào tồn tại.
- JWT HS256, thời hạn 60 phút. Token kiểm tra cục bộ ở mỗi service bằng khóa chung.
- Kiểm tra quyền hai lớp: gateway và từng service dùng cùng `POLICY`. Gọi thẳng vào cổng của service vẫn bị chặn.
- Báo cáo bị chặn với vai trò vận hành, đã kiểm thử ở cả gateway và service.
- Nhật ký `order_events` ghi người thực hiện từng thay đổi trạng thái đơn mua và đơn bán.

**Còn thiếu (chưa dùng cho triển khai thật):**

- Mật khẩu demo (`admin123`, `thukho123`, ...) công khai trong mã nguồn và tài liệu. Phải đổi trước khi dùng ở bất kỳ nơi nào ngoài máy cá nhân.
- Khóa JWT mặc định là giá trị mẫu. Phải đặt `JWT_SECRET` ngẫu nhiên, ít nhất 32 ký tự.
- Không thu hồi token. Khi đổi vai trò hoặc khóa tài khoản, phiên cũ vẫn dùng được đến khi hết hạn. Hướng xử lý: danh sách thu hồi hoặc giảm thời hạn token.
- Không có giới hạn tốc độ đăng nhập (chống dò mật khẩu).
- HTTP thuần, không TLS. Cần đặt sau reverse proxy có HTTPS.
- Không có khóa API cho tích hợp máy với máy.
- Nhật ký truy cập chưa được ghi riêng cho mọi request. Chỉ có nhật ký nghiệp vụ.

---

## 9. Kiểm thử và kết quả chạy thật

### 9.1. Bộ kiểm thử

Chạy `.venv/bin/python -m pytest -q`: **93 kiểm thử, tất cả đạt** (phiên bản 2.1).

| File | Nội dung |
|---|---|
| `tests/test_security.py` | Ma trận quyền theo endpoint, từ chối mặc định, báo cáo chỉ cho quản lý và kế toán |
| `tests/test_auth.py` | Băm mật khẩu, sáu tài khoản demo đăng nhập được với đúng vai trò, tạo người dùng chỉ ADMIN |
| `tests/test_purchasing.py` | Đơn nhỏ thẳng sang ORDERED, đơn lớn chờ duyệt, từ chối là trạng thái cuối, chỉ thủ kho nhận hàng, nhận từng phần, lỗi giữa chừng |
| `tests/test_sales.py` | Giá mặc định và chụp giá vốn, giao thành công, giao thất bại có bù trừ, bù trừ thất bại đánh dấu đối soát, chỉ thủ kho giao, cảnh báo tồn khi gửi |
| `tests/test_reporting.py` | Quyền truy cập báo cáo, tổng hợp, ABC, tỷ lệ nhận đủ, khách hàng, vòng quay có bù trừ |
| `tests/test_gateway.py` | Gateway chặn đúng vai trò, đăng nhập công khai, giao diện được phục vụ |
| `tests/test_codes.py` | Chuẩn hóa mã, chặn mã có dấu hoặc khoảng trắng, chữ số kiểm tra mã vạch, tra mã khớp tuyệt đối, cấm đổi mã, không dùng lại mã, số chứng từ liên tục |
| `tests/test_catalog.py`, `tests/test_inventory.py` | Kế thừa từ phiên bản 1 |

Kiểm thử tích hợp chạy catalog, inventory, sales và purchasing trong cùng tiến trình, và định tuyến lệnh gọi HTTP giữa chúng qua `routed_http` trong `tests/conftest.py`. Mỗi kiểm thử có DB riêng (`fresh_dbs`), nên kết quả không phụ thuộc thứ tự chạy.

### 9.2. Chạy thật

Đã khởi động cả bảy service trên cổng 9100–9106, nạp dữ liệu demo bằng `scripts/seed.py`, rồi chạy `scripts/demo_flow.py`. Kết quả từng bước:

1. MUA_HANG tạo đơn 30.000 thép (tổng 555.000.000 đ) → `PENDING_APPROVAL`.
2. QUAN_LY duyệt → `ORDERED`, người duyệt được ghi là `quanly`.
3. THU_KHO nhận đủ vào KHO-02 → `RECEIVED`.
4. BAN_HANG tạo đơn 500 thép và gửi → `SUBMITTED`, không có cảnh báo tồn.
5. THU_KHO giao → `SHIPPED`, lợi nhuận gộp 1.850.000 đ (500 × (22.200 − 18.500)).
6. Đơn vượt tồn → 409, hoàn tác đúng, tồn không đổi.
7. BAN_HANG đọc báo cáo → 403.
8. KE_TOAN đọc báo cáo: giá trị tồn 565.140.000 đ, doanh thu đã giao 11.100.000 đ, lợi nhuận gộp 1.850.000 đ.

Giao diện web đã được mở và kiểm tra bằng trình duyệt. Đăng nhập bằng `quanly` cho thấy tab Tổng quan với đơn chờ duyệt và đơn bán chờ giao, và tab Phân tích hiển thị đầy đủ sáu bảng báo cáo không có lỗi trong console.

### 9.3. Chưa kiểm chứng

- `docker compose config` hợp lệ với bảy service, nhưng **chưa build và chạy image** vì Docker daemon không chạy trong phiên làm việc này.
- Chưa kiểm thử tải. Chưa đo thời gian phản hồi của báo cáo với dữ liệu lớn.
- Chưa kiểm thử đồng thời nhiều người dùng bằng công cụ tự động. Tính đúng của khóa ghi chỉ được suy ra từ thiết kế (`BEGIN IMMEDIATE`) và một kiểm thử tuần tự.

---

## 10. Hạn chế và hướng phát triển

**Ưu tiên cao:**

1. ~~Idempotency cho nhận hàng.~~ **Đã làm ở phiên bản 2.1**: khóa idempotent ở inventory, phiếu nhập PENDING ở purchasing, tra cứu theo khóa ở sales. Chi tiết trong `docs/03-phan-tich-thiet-ke-huong-dich-vu.md` mục 7.
2. **Đối soát tự động** cho đơn có `needs_reconciliation = 1` và cho các phiếu `-BU` không có cặp.
3. **Thu hồi token** hoặc giảm thời hạn để giảm rủi ro khi đổi vai trò.
4. **Kiểm kê viên** (`KIEM_KE`) với điều chỉnh tồn cần duyệt. Đây là nơi phân tách nhiệm vụ rõ nhất còn thiếu.

**Ưu tiên trung bình:**

5. Giữ chỗ tồn khi gửi đơn bán, thay vì chỉ cảnh báo.
6. Tồn bình quân gia quyền theo lô nhập cho giá vốn chính xác.
7. Thuế GTGT trên hóa đơn và chiết khấu.
8. Kho dữ liệu đọc cho báo cáo khi dữ liệu lớn.
9. Kiểm tra `created_by != approved_by` nếu mở quyền lập đơn cho QUAN_LY.

**Ưu tiên thấp (phụ thuộc nhu cầu):**

10. Cổng cho nhà cung cấp và khách hàng.
11. Ứng dụng di động cho nhân viên giao hàng.
12. Khóa API cho tích hợp máy với máy.

**Điều cần làm trước khi dùng thật:** đổi toàn bộ mật khẩu demo, đặt `JWT_SECRET` mới, đặt sau HTTPS, và quyết định có tích hợp với phần mềm gốc hay không. Nếu có, việc tích hợp phải đi qua một lớp mới có kiểm soát, không ghi trực tiếp vào `kho.db`.
