# Mô hình use case: Quản lý cửa hàng vật liệu xây dựng v2

Tài liệu này viết lại mô hình use case theo hướng chuẩn hơn so với phiên bản 1:

- Tác nhân có quan hệ tổng quát hóa rõ ràng. ADMIN là vai trò tổng nên không lặp lại trong các bảng và sơ đồ nghiệp vụ.
- Use case được chia theo phân hệ. Mỗi phân hệ ứng với một nhóm dịch vụ, để truy vết được từ use case xuống thao tác của dịch vụ.
- Quan hệ «include» và «extend» được dùng đúng nghĩa UML: «include» là phần bắt buộc dùng lại, «extend» là phần chỉ chạy khi có điều kiện.
- Use case chính được đặc tả đầy đủ theo mẫu "fully dressed" của Cockburn: tác nhân chính, bên liên quan, tiền điều kiện, đảm bảo, kịch bản chính, mở rộng.

Nguồn tham khảo cho mẫu đặc tả: mẫu use case của A. Cockburn ([bản gốc](https://cs.otago.ac.nz/coursework/cosc461/uctempla.htm), [bản PDF](https://cis.bentley.edu/lwaguespack/CS360_Site/Downloads_files/Use%20Case%20Template%20(Cockburn).pdf)) và sách *Writing Effective Use Cases* ([InformIT](https://informit.com/store/writing-effective-use-cases-9780201702255)). Các nguồn này mô tả trường thông tin hơi khác nhau; tài liệu này chọn bộ trường phổ biến nhất.

Sơ đồ nằm trong `docs/diagrams/` (SVG) và `docs/pdf/so-do-use-case-v2.pdf`. Sinh lại bằng `python3 docs/diagrams/gen_use_cases.py`.

---

## 1. Tác nhân

| Tác nhân | Loại | Mô tả | Kế thừa từ |
|---|---|---|---|
| Người dùng nội bộ | Trừu tượng | Mọi nhân viên có tài khoản. Có use case Đăng nhập, Xem vai trò, Tra cứu tồn kho | — |
| Quản lý (`QUAN_LY`) | Chính | Duyệt chi tiền cho đơn mua lớn, theo dõi báo cáo | Người dùng nội bộ |
| Thủ kho (`THU_KHO`) | Chính | Quản lý vật tư, kho, nhập/xuất, nhận hàng, soạn hàng, giao hàng, xe và vận đơn | Người dùng nội bộ |
| Mua hàng (`MUA_HANG`) | Chính | Quản lý nhà cung cấp, lập và theo dõi đơn mua | Người dùng nội bộ |
| Bán hàng (`BAN_HANG`) | Chính | Quản lý khách hàng, lập và gửi đơn bán, báo mã nhận hàng cho khách | Người dùng nội bộ |
| Kế toán (`KE_TOAN`) | Chính | Đọc báo cáo tài chính và phân tích | Người dùng nội bộ |
| Người nhận hàng | Bên ngoài | Không có tài khoản. Tra cứu vận đơn công khai (tên, số điện thoại đã che), đọc mã nhận hàng 6 số cho người giao | — |

**ADMIN** là vai trò tổng: kế thừa cả năm vai trò nghiệp vụ, có thêm use case UC-A3 Tạo tài khoản. ADMIN không được ghi trong các bảng dưới đây và không được vẽ trong sơ đồ các phân hệ nghiệp vụ (xem sơ đồ `00-tac-nhan.svg`).

Hãng vận chuyển chưa là tác nhân thật: bản này chỉ có hãng mô phỏng (UC-V8), thủ kho bấm thay. GHN có môi trường staging nhưng chưa nối. Hệ thống không kết nối với phần mềm kho đang dùng thật.

---

## 2. Danh sách use case theo phân hệ

| Phân hệ (dịch vụ) | Mã | Use case | Tác nhân chính | Quan hệ |
|---|---|---|---|---|
| Tài khoản (auth, gateway) | UC-A1 | Đăng nhập | Người dùng nội bộ | Tiền điều kiện của mọi use case khác |
| | UC-A2 | Xem vai trò và quyền của mình | Người dùng nội bộ | |
| | UC-A3 | Tạo tài khoản và gán vai trò | chỉ ADMIN | |
| Danh mục và kho (catalog, inventory) | UC-K1 | Quản lý vật tư | Thủ kho | |
| | UC-K2 | Quản lý kho | Thủ kho | |
| | UC-K3 | Nhập kho lẻ (không theo đơn) | Thủ kho | «include» UC-K6 |
| | UC-K4 | Xuất kho lẻ (không theo đơn) | Thủ kho | «include» UC-K6 |
| | UC-K5 | Tra cứu tồn kho, cảnh báo tồn thấp | Người dùng nội bộ | |
| | UC-K6 | Ghi chứng từ kho | (không, được include) | Dùng lại bởi K3, K4, M5, B4, B11 |
| Mua hàng (purchasing) | UC-M1 | Quản lý nhà cung cấp | Mua hàng | |
| | UC-M2 | Lập đơn mua | Mua hàng | |
| | UC-M3 | Xác nhận đơn mua | Mua hàng | Điểm mở rộng: tổng tiền > hạn mức |
| | UC-M4 | Duyệt / từ chối đơn mua | Quản lý | «extend» UC-M3 |
| | UC-M5 | Nhận hàng theo đơn | Thủ kho | «include» UC-K6 |
| | UC-M6 | Hủy đơn mua | Mua hàng | |
| Bán hàng (sales) | UC-B1 | Quản lý khách hàng | Bán hàng | |
| | UC-B2 | Lập đơn bán | Bán hàng | |
| | UC-B3 | Gửi đơn bán | Bán hàng | «include» UC-K5 |
| | UC-B4 | Giao hàng theo đơn | Thủ kho | «include» UC-K6; điểm mở rộng: một dòng thất bại |
| | UC-B5 | Hủy đơn bán | Bán hàng | |
| | UC-B6 | Hoàn tác giao hàng (bù trừ) | (hệ thống tự chạy) | «extend» UC-B4 |
| | UC-B7 | Soạn hàng có quét mã | Thủ kho | Tiền điều kiện của UC-B4 (SALES_REQUIRE_PICKING=1) |
| | UC-B8 | Xem, mở khóa mã nhận hàng | Bán hàng | |
| | UC-B9 | Xác nhận khách đã nhận (khách tự lấy) | Bán hàng, Thủ kho | «include» UC-B10 |
| | UC-B10 | Kiểm mã nhận hàng | (không, được include) | Dùng lại bởi B9, V6; sai 5 lần thì khóa |
| | UC-B11 | Nhập lại hàng hoàn (hoàn kho) | Thủ kho; hệ thống khi có vận đơn | «include» UC-K6 |
| | UC-B12 | In phiếu soạn, phiếu giao, hóa đơn | Bán hàng, Thủ kho | |
| Vận chuyển (shipping) | UC-V1 | Quản lý xe giao hàng | Thủ kho | Loại xe theo trang đội xe TTP |
| | UC-V2 | Lập vận đơn | Thủ kho | «extend» UC-B4: giao bằng xe hoặc hãng |
| | UC-V3 | In nhãn kiện có mã QR | Thủ kho | |
| | UC-V4 | Quét nhãn kiện lên xe | Thủ kho | Chưa đủ kiện thì UC-V5 không cho xuất phát |
| | UC-V5 | Cập nhật hành trình giao | Thủ kho, Bán hàng | Điểm mở rộng: giao thành công, hoàn về |
| | UC-V6 | Báo giao thành công | (hệ thống) | «extend» UC-V5; «include» UC-B10 |
| | UC-V7 | Báo hoàn về kho | (hệ thống) | «extend» UC-V5; «include» UC-B11 |
| | UC-V8 | Mô phỏng hãng vận chuyển | Thủ kho | Chỉ để demo |
| | UC-V9 | Tra cứu vận đơn công khai | Người nhận hàng | Không cần đăng nhập |
| Báo cáo (reporting) | UC-R1 | Xem tổng quan và việc tồn đọng | Quản lý, Kế toán | |
| | UC-R2 | Phân tích bán hàng | Quản lý, Kế toán | |
| | UC-R3 | Phân tích tồn kho | Quản lý, Kế toán | |
| | UC-R4 | Đánh giá nhà cung cấp | Quản lý, Kế toán | |

**Vì sao không vẽ «include» Đăng nhập ở mọi use case.** Đăng nhập là điều kiện tiên quyết, không phải một bước trong mục tiêu của use case. Vẽ «include» lặp ở 39 use case làm sơ đồ rối mà không thêm thông tin. Thay vào đó, mọi đặc tả ghi tiền điều kiện "đã đăng nhập với vai trò ...".

**Vì sao UC-M4 là «extend» chứ không phải «include».** Duyệt chỉ xảy ra khi tổng tiền vượt hạn mức. Đơn nhỏ đi thẳng sang ORDERED. Phần chạy có điều kiện là «extend», và UC-M3 không cần biết đến UC-M4 để hoàn thành mục tiêu của mình.

**Vì sao UC-B6 là use case riêng.** Hoàn tác giao hàng có luồng riêng, có kết quả riêng (đơn trở về SUBMITTED hoặc bị đánh dấu cần đối soát) và có quy tắc riêng. Tách ra giúp đặc tả UC-B4 ngắn và rõ hơn.

**Vì sao UC-V2 là «extend» UC-B4.** Xuất kho xong vẫn có thể không có vận đơn: khách tự lấy (PICKUP). Vận đơn chỉ lập khi giao bằng xe của mình hoặc gửi hãng, nên đó là phần chạy có điều kiện.

**Vì sao UC-B10 nằm ở sales mà không nằm ở shipping.** Mã nhận hàng là bí mật của đơn bán: chỉ bán hàng xem, tài xế và thủ kho không xem được. Shipping chỉ hỏi sales "mã này đúng không" bằng token dịch vụ, không lưu mã.

---

## 3. Đặc tả chi tiết

### UC-A1 Đăng nhập

| Mục | Nội dung |
|---|---|
| Mục tiêu | Người dùng chứng minh danh tính để dùng các chức năng theo vai trò |
| Phạm vi, mức | Phân hệ Tài khoản; mức mục tiêu người dùng |
| Tác nhân chính | Người dùng nội bộ |
| Bên liên quan | Chủ hệ thống: chỉ người có tài khoản được vào. Người dùng: đăng nhập nhanh, thông báo lỗi không lộ thông tin |
| Tiền điều kiện | Tài khoản đã được ADMIN tạo và đang hoạt động |
| Kích hoạt | Người dùng mở giao diện hoặc client gọi API mà chưa có token |
| Đảm bảo tối thiểu | Không cấp token khi sai thông tin; thông báo lỗi giống nhau cho mọi trường hợp sai |
| Đảm bảo khi thành công | Người dùng nhận token có vai trò, hiệu lực 60 phút |
| Dịch vụ tham gia | gateway `POST /api/auth/login` → auth `POST /auth/login` |

Kịch bản chính:

1. Người dùng nhập tên đăng nhập và mật khẩu.
2. Gateway chuyển yêu cầu tới auth-service, không kiểm tra token.
3. Auth-service tìm tài khoản và so sánh mật khẩu đã băm (PBKDF2-SHA256).
4. Auth-service ký JWT chứa tên, vai trò, thời hạn và trả về.
5. Giao diện lưu token và hiện các chức năng theo vai trò.

Mở rộng:

- 3a. Sai tên hoặc mật khẩu, hoặc tài khoản bị khóa: trả 401 "Sai tên đăng nhập hoặc mật khẩu". Kết thúc.
- 5a. Token hết hạn khi đang dùng: mọi yêu cầu sau đó trả 401, giao diện hiện lại màn hình đăng nhập.

### UC-M2 Lập đơn mua

| Mục | Nội dung |
|---|---|
| Mục tiêu | Ghi nhận ý định mua hàng từ một nhà cung cấp vào một kho |
| Tác nhân chính | Mua hàng |
| Bên liên quan | Quản lý: đơn phải đúng nhà cung cấp và giá. Thủ kho: biết hàng sẽ về kho nào |
| Tiền điều kiện | Đã đăng nhập với vai trò MUA_HANG. Nhà cung cấp, kho, vật tư đã có |
| Đảm bảo tối thiểu | Không tạo đơn dở dang: hoặc tạo đủ mọi dòng, hoặc không tạo gì |
| Đảm bảo khi thành công | Đơn ở trạng thái DRAFT, ghi người lập và sự kiện CREATED |
| Dịch vụ tham gia | purchasing `POST /orders` → inventory `GET /warehouses/{id}`, catalog `GET /items/{id}` |

Kịch bản chính:

1. Người dùng chọn nhà cung cấp, kho nhập và các dòng vật tư, số lượng, đơn giá (có thể bỏ trống).
2. Purchasing kiểm tra nhà cung cấp trong dữ liệu của mình.
3. Purchasing hỏi inventory xem kho có tồn tại không.
4. Với từng dòng, purchasing hỏi catalog xem vật tư có tồn tại và đang dùng không. Dòng bỏ trống đơn giá lấy giá nhập tham chiếu trong catalog.
5. Purchasing cấp số đơn `PO-<năm>-<số thứ tự 5 chữ số>`, lưu đơn DRAFT và các dòng trong cùng một giao dịch, ghi sự kiện CREATED. Lỗi ở bước này thì bộ đếm số đơn cũng hoàn tác, số đơn không bị nhảy.

Mở rộng:

- 2a, 3a, 4a. Không tìm thấy nhà cung cấp, kho hoặc vật tư: trả 404, không lưu gì.
- 4b. Vật tư đã ngừng dùng: trả 422, không lưu gì.
- 3b, 4c. Inventory hoặc catalog không phản hồi: trả 503, không lưu gì.

### UC-M3 Xác nhận đơn mua (điểm mở rộng cho UC-M4)

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Mua hàng |
| Tiền điều kiện | Đơn ở trạng thái DRAFT |
| Đảm bảo khi thành công | Đơn sang ORDERED, hoặc PENDING_APPROVAL nếu vượt hạn mức |
| Điểm mở rộng | **Vượt hạn mức**: sau bước 2, nếu tổng tiền > `PO_APPROVAL_THRESHOLD` (mặc định 10.000.000 đ) |
| Dịch vụ tham gia | purchasing `POST /orders/{id}/confirm` |

Kịch bản chính:

1. Người dùng chọn đơn DRAFT và bấm Xác nhận.
2. Purchasing tính tổng tiền đơn.
3. Tổng tiền trong hạn mức: đơn chuyển sang ORDERED, ghi sự kiện kèm lý do.

Mở rộng:

- 1a. Đơn không ở DRAFT: trả 409.
- 3a. Vượt hạn mức: đơn chuyển sang PENDING_APPROVAL. UC-M4 bắt đầu.

### UC-M4 Duyệt / từ chối đơn mua («extend» UC-M3)

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Quản lý |
| Bên liên quan | Mua hàng: đơn được xử lý nhanh. Chủ doanh nghiệp: chi tiền lớn phải có người thứ hai xem |
| Tiền điều kiện | Đơn ở PENDING_APPROVAL |
| Đảm bảo khi thành công | Duyệt: đơn sang ORDERED, ghi `approved_by`. Từ chối: đơn sang REJECTED, ghi lý do |
| Quy tắc nghiệp vụ | Người lập đơn (MUA_HANG) không có quyền duyệt. Đây là phân tách nhiệm vụ |
| Dịch vụ tham gia | purchasing `POST /orders/{id}/approve`, `POST /orders/{id}/reject` |

Kịch bản chính:

1. Quản lý xem danh sách đơn chờ duyệt (UC-R1 có mục "việc tồn đọng").
2. Quản lý xem chi tiết đơn và bấm Duyệt.
3. Purchasing ghi người duyệt, chuyển đơn sang ORDERED.

Mở rộng:

- 2a. Quản lý bấm Từ chối và nhập lý do: đơn sang REJECTED. REJECTED là trạng thái cuối.
- 2b. Đơn không còn ở PENDING_APPROVAL (người khác đã xử lý): trả 409.

### UC-M5 Nhận hàng theo đơn («include» UC-K6)

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Thủ kho |
| Bên liên quan | Kế toán: số đã nhận khớp với tồn kho. Mua hàng: biết đơn nào đã về đủ |
| Tiền điều kiện | Đơn ở ORDERED |
| Đảm bảo tối thiểu | Không nhập kho hai lần cho cùng một phiếu, kể cả khi mạng lỗi và người dùng bấm lại |
| Đảm bảo khi thành công | Tồn kho tăng đúng số đã nhận; số đã nhận của dòng tăng tương ứng; đơn sang RECEIVED khi đủ |
| Dịch vụ tham gia | purchasing `POST /orders/{id}/receive` → inventory `POST /movements/receive` (có Idempotency-Key) |

Kịch bản chính:

1. Thủ kho chọn đơn, nhập số lượng thực nhận cho từng dòng.
2. Purchasing đối soát các phiếu nhập còn treo từ lần trước (nếu có), bằng đúng khóa cũ.
3. Purchasing kiểm tra số nhận không vượt số còn lại của từng dòng.
4. Với mỗi dòng: purchasing lưu phiếu PENDING có khóa idempotent, rồi gọi UC-K6 để nhập kho.
5. Kho ghi nhận; purchasing đánh dấu phiếu DONE và cộng số đã nhận.
6. Khi mọi dòng đủ, đơn sang RECEIVED và ghi thời điểm nhận đủ.

Mở rộng:

- 3a. Vượt số còn lại: trả 422, không gọi kho.
- 5a. Kho từ chối (ví dụ vật tư đã ngừng dùng, 4xx): phiếu FAILED, trả lỗi. Các dòng trước vẫn được ghi nhận.
- 5b. Kho không phản hồi hoặc lỗi 5xx: phiếu giữ PENDING, trả 503. Lần nhận hàng sau, bước 2 gửi lại cùng khóa; kho trả lại chứng từ cũ nếu đã ghi, không nhập lần hai.
- 5c. Đơn còn phiếu PENDING thì không hủy được (UC-M6 trả 409).

### UC-B3 Gửi đơn bán («include» UC-K5)

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Bán hàng |
| Tiền điều kiện | Đơn ở DRAFT |
| Đảm bảo khi thành công | Đơn sang SUBMITTED, kèm cảnh báo các dòng đang thiếu tồn |
| Quy tắc nghiệp vụ | Gửi đơn chỉ cảnh báo, không giữ chỗ tồn. Kiểm tra tồn thật diễn ra lúc giao hàng |
| Dịch vụ tham gia | sales `POST /orders/{id}/submit` → inventory `GET /stock` |

Kịch bản chính:

1. Người bán chọn đơn DRAFT và bấm Gửi.
2. Với từng dòng, sales tra cứu tồn hiện tại (UC-K5).
3. Sales chuyển đơn sang SUBMITTED và trả danh sách cảnh báo thiếu tồn.

Mở rộng:

- 2a. Inventory không phản hồi: trả 503, đơn giữ DRAFT.

### UC-B4 Giao hàng theo đơn («include» UC-K6, điểm mở rộng cho UC-B6)

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Thủ kho |
| Bên liên quan | Bán hàng: khách nhận đủ hàng. Kế toán: tồn kho và doanh thu khớp nhau |
| Tiền điều kiện | Đơn ở SUBMITTED |
| Đảm bảo tối thiểu | Tất cả hoặc không: hoặc xuất đủ mọi dòng, hoặc tồn kho trở lại như trước. Nếu không chắc chắn, đơn được đánh dấu cần đối soát |
| Đảm bảo khi thành công | Tồn giảm đúng số giao; đơn SHIPPED, ghi người giao và thời điểm |
| Điểm mở rộng | **Một dòng thất bại**: ở bước 3, kho từ chối hoặc không xác định được kết quả |
| Dịch vụ tham gia | sales `POST /orders/{id}/ship` → inventory `POST /movements/issue`, `GET /movements/by-key/{key}` |

Kịch bản chính:

1. Thủ kho chọn đơn SUBMITTED và bấm Giao hàng.
2. Sales tạo một mã lượt giao. Mỗi dòng có một khóa idempotent riêng.
3. Với từng dòng, sales gọi UC-K6 để xuất kho.
4. Mọi dòng thành công: sales ghi số đã giao, chuyển đơn sang SHIPPED.

Mở rộng:

- 3a. Kho không phản hồi: sales tra cứu chứng từ theo khóa. Đã có thì coi là thành công và đi tiếp; chưa có thì coi là thất bại.
- 3b. Kho từ chối (thiếu tồn): UC-B6 bắt đầu.
- 3c. Tra cứu theo khóa cũng không được: UC-B6 bắt đầu, và đơn chắc chắn bị đánh dấu cần đối soát.

### UC-B6 Hoàn tác giao hàng («extend» UC-B4)

| Mục | Nội dung |
|---|---|
| Tác nhân | Không có tác nhân trực tiếp; chạy trong UC-B4 |
| Đảm bảo khi thành công | Mọi dòng đã xuất trong lượt này được nhập lại; đơn giữ SUBMITTED; trả 409 |
| Đảm bảo tối thiểu | Không hoàn tác chắc chắn được thì đơn có `needs_reconciliation = 1` và sự kiện COMPENSATION_FAILED; trả 500 |
| Dịch vụ tham gia | inventory `POST /movements/receive` với khóa `<khóa xuất>-BU`, chứng từ `<mã đơn>-BU` |

Kịch bản chính:

1. Với từng dòng đã xuất trong lượt, sales gọi nhập lại với khóa bù trừ riêng.
2. Mọi dòng nhập lại thành công: ghi sự kiện SHIP_ROLLED_BACK.

Mở rộng:

- 1a. Kho không phản hồi khi bù trừ: thử lại một lần với cùng khóa (an toàn vì idempotent).
- 1b. Vẫn thất bại: đánh dấu đơn cần đối soát. Quản lý thấy đơn này trong UC-R1.

### UC-R2 Phân tích bán hàng

| Mục | Nội dung |
|---|---|
| Tác nhân chính | Quản lý, Kế toán |
| Tiền điều kiện | Đã đăng nhập với vai trò QUAN_LY hoặc KE_TOAN |
| Đảm bảo khi thành công | Hiện doanh thu, giá vốn, lợi nhuận gộp theo tháng, phân loại ABC, lợi nhuận theo khách |
| Quy tắc nghiệp vụ | Chỉ tính đơn SHIPPED. Giá vốn là giá nhập chụp lúc lập đơn |
| Dịch vụ tham gia | reporting `GET /reports/sales-by-month`, `/reports/abc`, `/reports/margin-by-customer` → sales, catalog |

Kịch bản chính:

1. Người dùng mở tab Phân tích.
2. Reporting lấy đơn đã giao từ sales và danh mục từ catalog.
3. Reporting tính chỉ số và trả bảng.

Mở rộng:

- 1a. Vai trò khác (Thủ kho, Mua hàng, Bán hàng): trả 403 ở cả gateway và reporting.
- 2a. Sales hoặc catalog không phản hồi: trả 503 cho báo cáo đó.

### UC-K1 Quản lý vật tư

| Mục | Nội dung |
|---|---|
| Mục tiêu | Mỗi loại hàng có đúng một mã, ai đọc mã cũng ra đúng loại hàng đó |
| Tác nhân chính | Thủ kho |
| Bên liên quan | Mua hàng, Bán hàng: chọn đúng vật tư khi lập đơn. Kế toán: mã trên chứng từ cũ vẫn tra ra đúng hàng |
| Tiền điều kiện | Đã đăng nhập với vai trò THU_KHO |
| Đảm bảo tối thiểu | Không có hai vật tư cùng mã, không có hai vật tư cùng mã vạch |
| Đảm bảo khi thành công | Vật tư được lưu trong `catalog.db`, bảng `items`, với mã đã chuẩn hóa |
| Dịch vụ tham gia | catalog `POST /items`, `PUT /items/{id}`, `DELETE /items/{id}`, `GET /items/lookup/{mã hoặc mã vạch}` |

Kịch bản chính (thêm vật tư):

1. Thủ kho nhập mã, tên, đơn vị, nhóm, tồn tối thiểu, giá nhập tham chiếu, và mã vạch in trên bao bì nếu có.
2. Catalog chuẩn hóa mã: bỏ khoảng trắng hai đầu, đổi chữ hoa, chỉ nhận chữ không dấu, số và `- _ .`.
3. Catalog kiểm tra chữ số cuối của mã vạch theo thuật toán Mod 10 của GS1.
4. Catalog lưu vật tư. Ràng buộc `UNIQUE` trên cột `code` và `barcode` chặn trùng ở mức cơ sở dữ liệu.

Mở rộng:

- 2a. Mã có dấu, có khoảng trắng giữa, hoặc ký tự lạ: trả 422, không lưu.
- 3a. Mã vạch sai chữ số kiểm tra (quét hoặc gõ nhầm): trả 422, không lưu.
- 4a. Trùng mã với vật tư khác, kể cả vật tư đã ngừng dùng: trả 409. Mã đã dùng không được cấp lại cho hàng khác.
- 4b. Mã vạch đã gắn với vật tư khác: trả 409, báo tên mã đang giữ mã vạch đó.
- Sửa vật tư: được sửa tên, đơn vị, nhóm, tồn tối thiểu, giá, mã vạch. Gửi mã khác mã cũ: trả 409. Mã tạo sai thì ngừng dùng vật tư đó và tạo vật tư mới.
- Ngừng dùng: xóa mềm (`active = 0`). Vật tư vẫn tra được để đọc chứng từ cũ, nhưng không nhập, xuất, đặt mua hay bán được nữa (422).

### Các use case còn lại (dạng tóm tắt)

| Mã | Tóm tắt |
|---|---|
| UC-A2 | Người dùng xem vai trò của mình (`GET /auth/me`) và danh sách vai trò (`GET /auth/roles`) |
| UC-A3 | ADMIN tạo tài khoản với một trong năm vai trò nghiệp vụ hoặc ADMIN. Trùng tên trả 409 |
| UC-K2 | Thủ kho tạo kho. Trùng mã trả 409 |
| UC-K3, K4 | Thủ kho nhập hoặc xuất lẻ, không theo đơn (ví dụ tồn đầu kỳ). Dùng UC-K6 |
| UC-K5 | Mọi người xem tồn theo kho, danh sách vật tư dưới mức tối thiểu, và tra một vật tư theo mã hoặc mã vạch (khớp tuyệt đối, kèm tồn ở từng kho) |
| UC-K6 | Ghi một chứng từ nhập hoặc xuất, khóa ghi để tránh tranh chấp, không cho xuất quá tồn, hỗ trợ Idempotency-Key |
| UC-M1 | Mua hàng thêm nhà cung cấp. Trùng mã trả 409 |
| UC-M6 | Mua hàng hủy đơn chưa nhận hàng nào và không còn phiếu nhập treo |
| UC-B1 | Bán hàng thêm khách hàng. Trùng mã trả 409 |
| UC-B2 | Bán hàng lập đơn DRAFT. Giá bán mặc định = giá nhập × (1 + `SALES_MARKUP`). Chụp giá vốn vào dòng |
| UC-B5 | Bán hàng hủy đơn DRAFT hoặc SUBMITTED |
| UC-R1 | Quản lý, Kế toán xem tổng quan: giá trị tồn, doanh thu, lợi nhuận, đơn chờ duyệt, đơn chờ giao, đơn cần đối soát |
| UC-R3 | Giá trị tồn theo vật tư, vòng quay tồn và số ngày tồn trong kỳ |
| UC-R4 | Tỷ lệ nhận đủ và thời gian giao trung bình theo nhà cung cấp, chỉ tính đơn đã duyệt |

---

## 4. Ma trận truy vết use case → thao tác dịch vụ

Mỗi use case được hiện thực bởi một hoặc vài thao tác dịch vụ. Ma trận này là cầu nối giữa phân tích nghiệp vụ và thiết kế hướng dịch vụ (xem `docs/03-phan-tich-thiet-ke-huong-dich-vu.md`).

| Use case | Dịch vụ tác vụ (điều phối) | Dịch vụ thực thể được gọi | Dịch vụ tiện ích |
|---|---|---|---|
| UC-A1, A2, A3 | — | — | auth, gateway |
| UC-K1 | — | catalog | gateway |
| UC-K2, K3, K4, K6 | — | inventory (→ catalog) | gateway |
| UC-K5 | — | inventory (→ catalog) | gateway |
| UC-M1, M2, M3, M4, M6 | purchasing | catalog, inventory (chỉ đọc) | gateway |
| UC-M5 | purchasing | inventory (ghi, idempotent) | gateway |
| UC-B1, B2, B3, B5 | sales | catalog, inventory (chỉ đọc) | gateway |
| UC-B4, B6 | sales | inventory (ghi, idempotent, tra cứu theo khóa) | gateway |
| UC-B7 | sales | inventory (/stock/plan, chỉ đọc, chưa trừ tồn) | gateway |
| UC-B8, B9, B10, B12 | sales | — | gateway |
| UC-B11 | sales | inventory (ghi lại đúng lô, idempotent) | gateway |
| UC-V1..V5, V8 | shipping | sales (lập vận đơn từ đơn bán) | gateway |
| UC-V6, V7 | shipping | sales (kiểm mã, báo giao, hoàn kho; token dịch vụ 2 phút) | gateway |
| UC-V9 | shipping | — | gateway (đường công khai duy nhất) |
| UC-R1..R4 | reporting | catalog, inventory, purchasing, sales (chỉ đọc) | gateway |

Nhận xét: inventory là dịch vụ được dùng lại nhiều nhất (UC-K6 được 5 use case include). Đây là lý do khóa idempotent và tra cứu theo khóa được đặt ở inventory: một lần làm, mọi dịch vụ tác vụ đều dùng được.
