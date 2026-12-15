# Phân tích và thiết kế hướng dịch vụ: Quản lý cửa hàng vật liệu xây dựng v2

Tài liệu này xem lại hệ thống theo phương pháp phân tích và thiết kế hướng dịch vụ (service-oriented analysis and design): hệ thống cần những dịch vụ nào, mỗi dịch vụ thuộc lớp nào, đã đạt các nguyên tắc thiết kế dịch vụ đến đâu, và cần cải thiện gì. Phần cuối ghi lại các cải tiến đã làm trong vòng này và lộ trình tiếp theo.

Tài liệu liên quan: mô hình use case ở [04-dac-ta-use-case.md](04-dac-ta-use-case.md), phân tích vai trò, Saga và chỉ số báo cáo ở [02-phan-tich-chuyen-sau.md](02-phan-tich-chuyen-sau.md).

---

## 1. Phương pháp và nguồn tham khảo

**Tám nguyên tắc thiết kế dịch vụ của Thomas Erl.** Erl công bố các nguyên tắc từ năm 2005, sau đó hệ thống hóa trong sách *SOA Principles of Service Design* (2007): hợp đồng dịch vụ chuẩn hóa, liên kết lỏng, trừu tượng hóa, tái sử dụng, tự trị, phi trạng thái, khả năng khám phá, khả năng kết hợp. Nguồn: [Service-orientation design principles](https://www.wikipedia.org/wiki/Service-orientation_design_principles) (bài này chỉ liệt kê đầy đủ bốn nguyên tắc đầu), [chương sách trên InformIT](https://informit.com/articles/article.aspx?p=2755721), [trang sách trên O'Reilly](https://oreilly.com/library/view/soa-principles-of/9780132344821). Một bài trên InfoQ cho rằng các nguyên tắc này cần cập nhật vì ra đời trong thời kỳ Web Service: [Updated SOA principles](https://www.infoq.com/articles/updated-soa-principles). Tài liệu này dùng tám nguyên tắc làm khung đánh giá, có lưu ý cách hiểu hiện đại ở mục 6.

**Quy trình phân tích hướng dịch vụ.** Mục tiêu là xác định và mô hình hóa các dịch vụ ứng viên. Nguồn chính của ứng viên là mô hình quy trình nghiệp vụ; dịch vụ thực thể lấy từ mô hình miền; dịch vụ tiện ích lấy từ các chức năng hạ tầng dùng chung. Nên mô hình dịch vụ thực thể và tiện ích trước, rồi đến dịch vụ tác vụ, cuối cùng là phần điều phối. Nguồn: phương pháp JBoss Savara ([tạo mô hình dịch vụ](https://docs.jboss.org/savara/methodology/latest/jboss_soa_plugin/tasks/create_service_model_526BF25C.html), [dịch vụ thực thể](https://docs.jboss.org/savara/methodology/latest/jboss_soa_plugin/tasks/model_entity_services_15D43DF6.html), [dịch vụ tác vụ](https://docs.jboss.org/savara/methodology/latest/jboss_soa_plugin/tasks/model_task_services_64D63726.html), [dịch vụ tiện ích](https://docs.jboss.org/savara/methodology/latest/jboss_soa_plugin/tasks/model_utility_services_179F2D80.html)) và [một bài nghiên cứu của KIT](https://publikationen.bibliothek.kit.edu/1000028438/2944150). Các nguồn này là bản tóm tắt phương pháp của Erl, không phải trích từ sách gốc.

**Ba lớp dịch vụ.**

- *Dịch vụ thực thể (entity)*: xoay quanh một thực thể nghiệp vụ, không phụ thuộc quy trình, dễ tái sử dụng.
- *Dịch vụ tác vụ (task)*: chứa logic của một quy trình cụ thể mà không thuộc về một thực thể nào, nên không dùng chung được cho quy trình khác.
- *Dịch vụ tiện ích (utility)*: chức năng hạ tầng dùng chung, không có logic nghiệp vụ.

**Mẫu xử lý dữ liệu phân tán.** Saga chia một giao dịch lớn thành chuỗi giao dịch cục bộ; các bước thử lại phải idempotent để Saga đi được tới trạng thái cuối khi có lỗi tạm thời ([Azure: Saga pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/saga)). Transactional outbox đảm bảo sự kiện được gửi khi và chỉ khi giao dịch DB commit, không cần hai pha commit ([microservices.io: Transactional outbox](https://microservices.io/patterns/data/transactional-outbox)).

---

## 2. Các bước đã áp dụng

| Bước | Việc làm | Kết quả |
|---|---|---|
| 1. Phân rã quy trình | Tách ba quy trình nghiệp vụ chính thành các bước, gắn tác nhân | Mục 3 |
| 2. Xác định ứng viên | Lấy dịch vụ thực thể từ thực thể dữ liệu, dịch vụ tác vụ từ quy trình, dịch vụ tiện ích từ hạ tầng | Mục 4.1 |
| 3. Gộp, tách ứng viên | Quyết định ứng viên nào thành dịch vụ riêng, ứng viên nào gộp, ghi lý do | Mục 4.2 |
| 4. Danh bạ dịch vụ | Mô tả lớp, dữ liệu sở hữu, phụ thuộc của từng dịch vụ; công bố ở `GET /api/services` | Mục 4.3 |
| 5. Hợp đồng dịch vụ | Chuẩn hóa định dạng, mã lỗi, header dùng chung | Mục 5 |
| 6. Thành phần và điều phối | Thiết kế ba luồng kết hợp dịch vụ | Mục 5.3 |
| 7. Đánh giá theo nguyên tắc | Chấm hệ thống theo tám nguyên tắc, tìm khoảng trống | Mục 6 |
| 8. Cải tiến | Làm các cải tiến ưu tiên cao, có kiểm thử | Mục 7 |

---

## 3. Phân rã quy trình nghiệp vụ

### P1. Mua hàng (procure-to-stock)

| Bước | Tác nhân | Năng lực cần có | Thực thể dùng |
|---|---|---|---|
| Chọn nhà cung cấp | Mua hàng | Tra cứu, thêm nhà cung cấp | Nhà cung cấp |
| Lập đơn | Mua hàng | Kiểm tra kho, kiểm tra vật tư, lấy giá tham chiếu, lưu đơn | Kho, Vật tư, Đơn mua |
| Xác nhận | Mua hàng | So tổng tiền với hạn mức | Đơn mua |
| Duyệt (khi vượt hạn mức) | Quản lý | Duyệt, từ chối, ghi người duyệt | Đơn mua |
| Nhận hàng | Thủ kho | Ghi nhập kho, cập nhật số đã nhận | Đơn mua, Tồn kho, Chứng từ kho |
| Đóng đơn | Hệ thống | Đổi trạng thái khi nhận đủ | Đơn mua |

### P2. Bán hàng (order-to-ship)

| Bước | Tác nhân | Năng lực cần có | Thực thể dùng |
|---|---|---|---|
| Chọn khách hàng | Bán hàng | Tra cứu, thêm khách hàng | Khách hàng |
| Lập đơn | Bán hàng | Kiểm tra kho, vật tư, tính giá bán, chụp giá vốn | Kho, Vật tư, Đơn bán |
| Gửi đơn | Bán hàng | Tra cứu tồn, cảnh báo thiếu | Đơn bán, Tồn kho |
| Giao hàng | Thủ kho | Xuất kho từng dòng, hoàn tác nếu lỗi | Đơn bán, Tồn kho, Chứng từ kho |

### P3. Quản trị kho và báo cáo

| Bước | Tác nhân | Năng lực cần có | Thực thể dùng |
|---|---|---|---|
| Quản lý danh mục, kho | Thủ kho | Thêm, sửa, ngừng vật tư; tạo kho | Vật tư, Kho |
| Nhập/xuất lẻ | Thủ kho | Ghi chứng từ kho | Tồn kho, Chứng từ kho |
| Theo dõi, phân tích | Quản lý, Kế toán | Tổng hợp từ nhiều nguồn | Tất cả, chỉ đọc |

Năng lực "ghi chứng từ kho" xuất hiện ở cả ba quy trình. Đây là ứng viên tái sử dụng rõ nhất.

---

## 4. Danh mục dịch vụ

### 4.1. Ứng viên dịch vụ

| Ứng viên | Lớp | Nguồn xác định | Năng lực chính |
|---|---|---|---|
| Vật tư | Thực thể | Thực thể Vật tư | Tra cứu, thêm, sửa, ngừng dùng |
| Kho và tồn kho | Thực thể | Thực thể Kho, Tồn, Chứng từ kho | Tồn theo kho, ghi nhập/xuất, cảnh báo |
| Đối tác (NCC, khách hàng) | Thực thể | Thực thể Nhà cung cấp, Khách hàng | Tra cứu, thêm đối tác |
| Đơn mua | Thực thể | Thực thể Đơn mua | Lưu, đọc đơn và dòng |
| Đơn bán | Thực thể | Thực thể Đơn bán | Lưu, đọc đơn và dòng |
| Quy trình mua hàng | Tác vụ | Quy trình P1 | Xác nhận, duyệt, nhận hàng |
| Quy trình bán hàng | Tác vụ | Quy trình P2 | Gửi, giao hàng, hoàn tác |
| Báo cáo | Tác vụ | Quy trình P3 | Tổng hợp chỉ số |
| Xác thực, tài khoản | Tiện ích | Hạ tầng | Đăng nhập, cấp token, tạo tài khoản |
| Cổng API | Tiện ích | Hạ tầng | Một cửa vào, kiểm tra quyền, danh bạ dịch vụ |
| Theo dõi, nhật ký | Tiện ích | Hạ tầng | Mã theo dõi, log |

### 4.2. Quyết định gộp và tách

| Quyết định | Lý do | Đánh đổi |
|---|---|---|
| Vật tư → `catalog` riêng | Được mọi quy trình đọc, ít thay đổi | Mọi lần ghi kho phải hỏi catalog (xem nguyên tắc tự trị) |
| Kho và tồn kho → `inventory` riêng | Năng lực dùng lại nhiều nhất, cần khóa ghi tập trung để không xuất quá tồn | — |
| Đơn mua + Quy trình mua hàng → gộp vào `purchasing` | Đơn mua chỉ được quy trình mua hàng dùng; tách riêng thì mọi bước phải gọi qua mạng mà không tăng tái sử dụng | Logic thực thể và logic quy trình nằm chung một dịch vụ |
| Đơn bán + Quy trình bán hàng → gộp vào `sales` | Lý do tương tự | Tương tự |
| Đối tác → **đang** nằm trong `purchasing` (NCC) và `sales` (khách hàng) | Đơn giản cho bản demo | **Khoảng trống**: một công ty vừa là NCC vừa là khách sẽ bị lưu hai nơi. Nên tách thành `partner-service` (lộ trình, mục 8) |
| Báo cáo → `reporting` không có DB | Đọc thẳng số liệu gốc, không đồng bộ | Phụ thuộc vào cả bốn dịch vụ khi chạy (xem mục 6) |
| Xác thực → `auth`; cổng → `gateway` | Tách chức năng hạ tầng khỏi nghiệp vụ | — |
| Theo dõi, nhật ký → thư viện dùng chung `common/observability.py` | Chức năng cắt ngang, không cần là dịch vụ riêng ở quy mô này | Khi nhiều máy chủ cần hệ thống log tập trung |

### 4.3. Danh bạ dịch vụ

Gateway công bố danh bạ ở `GET /api/services` (dữ liệu tĩnh trong `common/registry.py` cộng trạng thái và phiên bản đọc trực tiếp từ từng dịch vụ).

| Dịch vụ | Lớp | Dữ liệu sở hữu | Gọi tới | Được gọi bởi |
|---|---|---|---|---|
| gateway | Tiện ích | — | mọi dịch vụ | client |
| auth | Tiện ích | users | — | gateway |
| catalog | Thực thể | items | — | inventory, purchasing, sales, reporting |
| inventory | Thực thể | warehouses, stock, movements | catalog | purchasing, sales, reporting |
| purchasing | Tác vụ | suppliers, purchase_orders, po_lines, receipts, order_events | catalog, inventory | reporting |
| sales | Tác vụ | customers, sales_orders, so_lines, order_events | catalog, inventory | reporting |
| reporting | Tác vụ | — | catalog, inventory, purchasing, sales | gateway |

**Kiểm tra quy tắc phân lớp.** Dịch vụ thực thể không gọi dịch vụ tác vụ; dịch vụ tác vụ gọi dịch vụ thực thể; không có vòng phụ thuộc. Lệnh gọi duy nhất giữa hai dịch vụ thực thể là inventory → catalog (kiểm tra vật tư trước khi ghi kho). Lệnh này chấp nhận được vì luôn đi một chiều.

---

## 5. Hợp đồng và thành phần dịch vụ

### 5.1. Chuẩn hợp đồng dùng chung

| Hạng mục | Quy ước |
|---|---|
| Giao thức, định dạng | REST, JSON, UTF-8 |
| Mô tả hợp đồng | OpenAPI do FastAPI sinh, ở `/openapi.json` và `/docs` của mỗi dịch vụ; phiên bản ghi trong `info.version` |
| Định dạng lỗi | `{"detail": "<thông báo tiếng Việt>"}` ở mọi dịch vụ. Riêng lỗi 422 do FastAPI kiểm tra dữ liệu vào thì `detail` là danh sách `{loc, msg}`; giao diện ghép các `msg` thành một câu |
| Mã lỗi | 401 chưa đăng nhập, 403 sai vai trò, 404 không tồn tại, 409 xung đột trạng thái, 422 dữ liệu sai, 503 dịch vụ phụ thuộc không phản hồi, 500 cần đối soát tay |
| Header `Authorization` | `Bearer <JWT>`, được chuyển tiếp khi dịch vụ tác vụ gọi dịch vụ thực thể, để quyền luôn là quyền của người thao tác |
| Header `Idempotency-Key` | Trên `POST /movements/receive` và `/movements/issue`. Gửi lại cùng khóa thì kho trả lại chứng từ cũ, không ghi lần hai |
| Mã nghiệp vụ | Mã vật tư, kho, nhà cung cấp, khách hàng: chữ không dấu, số, `- _ .`, tự đổi chữ hoa; duy nhất trong dịch vụ sở hữu; mã vật tư không đổi sau khi tạo. Dịch vụ tham chiếu nhau bằng khóa `id`, không bằng mã chữ. Xem `docs/05-quan-ly-ma-va-dinh-danh.md` |
| Số chứng từ | Đơn mua `PO-<năm>-<số thứ tự>`, đơn bán `SO-<năm>-<số thứ tự>`, cấp trong cùng giao dịch với đơn |
| Header `X-Request-ID` | Gateway sinh nếu client chưa gửi; mọi dịch vụ trả lại, ghi log và ghi vào nhật ký nghiệp vụ; được chuyển tiếp khi gọi dịch vụ khác |
| Phân quyền | Bảng `POLICY` duy nhất, áp ở cả gateway và từng dịch vụ. ADMIN là vai trò tổng, không ghi trong bảng |

### 5.2. Năng lực theo dịch vụ (thao tác ghi)

| Dịch vụ | Thao tác | Vai trò nghiệp vụ |
|---|---|---|
| catalog | `POST /items`, `PUT /items/{id}`, `DELETE /items/{id}` | THU_KHO |
| inventory | `POST /warehouses`, `POST /movements/receive`, `POST /movements/issue` | THU_KHO |
| purchasing | `POST /suppliers`, `/orders`, `/orders/{id}/confirm`, `/orders/{id}/cancel` | MUA_HANG |
| purchasing | `POST /orders/{id}/approve`, `/orders/{id}/reject` | QUAN_LY |
| purchasing | `POST /orders/{id}/receive` | THU_KHO |
| sales | `POST /customers`, `/orders`, `/orders/{id}/submit`, `/orders/{id}/cancel` | BAN_HANG |
| sales | `POST /orders/{id}/ship` | THU_KHO |
| reporting | `GET /reports/{tên}` (đọc nhưng có giới hạn) | QUAN_LY, KE_TOAN |
| auth | `POST /auth/users` | chỉ ADMIN |

### 5.3. Ba luồng kết hợp dịch vụ

| Luồng | Kiểu | Nhất quán | Cơ chế chịu lỗi |
|---|---|---|---|
| Nhận hàng (purchasing → inventory) | Điều phối, từng dòng commit riêng | Từng phần: dòng nào kho đã ghi thì được ghi nhận | Phiếu nhập PENDING lưu trước khi gọi kho, Idempotency-Key, thử lại một lần khi lỗi mạng, đối soát phiếu treo ở lần gọi sau |
| Giao hàng (sales → inventory) | Saga điều phối với bù trừ | Tất cả hoặc không ở mức nghiệp vụ | Idempotency-Key cho từng lệnh xuất và lệnh bù trừ, tra cứu theo khóa khi không rõ kết quả, thử lại bù trừ một lần, đánh dấu cần đối soát |
| Báo cáo (reporting → 4 dịch vụ) | API composition, chỉ đọc | Đọc số liệu gốc tại thời điểm gọi | Lỗi một dịch vụ thì báo cáo cần nó trả 503 |

---

## 6. Đánh giá theo tám nguyên tắc

Thang: **Đạt**, **Một phần**, **Chưa đạt**. Cột "Sau vòng này" phản ánh các cải tiến ở mục 7.

| Nguyên tắc | Ý nghĩa ngắn | Trước | Sau vòng này | Bằng chứng | Còn thiếu |
|---|---|---|---|---|---|
| Hợp đồng chuẩn hóa | Mọi dịch vụ theo cùng quy ước hợp đồng | Một phần | Đạt phần lớn | OpenAPI, định dạng lỗi chung, bảng mã lỗi, header dùng chung (mục 5.1) | Chưa có phiên bản trong đường dẫn; chưa có kiểm thử hợp đồng giữa dịch vụ |
| Liên kết lỏng | Dịch vụ ít phụ thuộc vào cách cài đặt của nhau | Một phần | Một phần | Chỉ giao tiếp qua API, không đọc DB của nhau | Gọi đồng bộ: purchasing, sales cần catalog và inventory phải đang chạy |
| Trừu tượng hóa | Ẩn chi tiết bên trong | Đạt | Đạt | DB và bảng nội bộ không lộ ra ngoài; client chỉ thấy gateway | — |
| Tái sử dụng | Năng lực dùng được cho nhiều quy trình | Đạt | Đạt | Ghi chứng từ kho dùng cho 4 use case; idempotency đặt ở inventory nên mọi dịch vụ tác vụ hưởng lợi | Đối tác chưa tách nên chưa tái sử dụng được |
| Tự trị | Dịch vụ kiểm soát môi trường chạy của mình | Một phần | Một phần | DB riêng, triển khai riêng | Mỗi lần ghi kho vẫn phải hỏi catalog; chưa có bộ nhớ đệm hay sao chép dữ liệu tham chiếu |
| Phi trạng thái | Không giữ trạng thái phiên trong bộ nhớ | Một phần | Đạt | JWT; trạng thái của luồng nhiều bước nằm trong DB (phiếu nhập `receipts`, `order_events`) chứ không nằm trong bộ nhớ | — |
| Khả năng khám phá | Có thể tìm và hiểu dịch vụ | Một phần | Đạt phần lớn | `GET /api/services` (lớp, năng lực, phụ thuộc, quyền, phiên bản, trạng thái), `/api/docs`, OpenAPI | Danh bạ tĩnh; chưa có service registry động khi chạy nhiều bản sao |
| Khả năng kết hợp | Dịch vụ ghép được thành luồng lớn hơn | Một phần | Đạt | Ba luồng kết hợp; khóa idempotent làm mọi luồng thử lại an toàn | Chưa có kết hợp theo sự kiện |

**Cách hiểu hiện đại.** Với kiến trúc microservices, "liên kết lỏng" và "tự trị" thường được hiểu thêm ở mức thời gian chạy: dịch vụ vẫn làm việc được khi dịch vụ khác tạm ngừng. Theo tiêu chí này, hệ thống hiện chỉ đạt một phần, vì mọi luồng ghi đều gọi đồng bộ. Hướng khắc phục nằm ở lộ trình P1 (mục 8).

---

## 7. Cải tiến đã thực hiện trong vòng này

| Cải tiến | Nguyên tắc / mẫu | Thay đổi | Kiểm thử |
|---|---|---|---|
| ADMIN là vai trò tổng, không ghi trong bảng quyền | Hợp đồng chuẩn hóa (bảng quyền gọn, không lặp) | `common/security.py`: `SUPER_ROLE`, `POLICY` chỉ ghi vai trò nghiệp vụ; giao diện, tài liệu, sơ đồ bỏ ADMIN khỏi bảng | `test_admin_is_not_listed_but_passes_every_rule` |
| Khóa idempotent ở kho | Saga cần bước idempotent; khả năng kết hợp | `inventory`: cột `idem_key` duy nhất, header `Idempotency-Key`, `GET /movements/by-key/{key}`; khóa trùng nội dung khác trả 409 | `test_inventory_replays_same_idempotency_key` |
| Nhận hàng không nhập trùng khi lỗi mạng | Phi trạng thái, chịu lỗi | `purchasing`: bảng `receipts` (PENDING/DONE/FAILED), lưu phiếu trước khi gọi kho, đối soát phiếu treo, chặn hủy khi còn phiếu treo, thử lại một lần | `test_timeout_leaves_pending_receipt_and_retry_does_not_double_receive`, `test_rejected_receipt_is_marked_failed_not_pending` |
| Saga giao hàng xử lý "không rõ kết quả" | Saga, idempotent consumer | `sales`: khóa cho từng lệnh xuất và bù trừ, tra cứu theo khóa thay vì đoán, thử lại bù trừ | `test_lost_response_on_issue_is_resolved_by_key_lookup` |
| Mã theo dõi xuyên dịch vụ | Khả năng kết hợp, vận hành | `common/observability.py`: `X-Request-ID` ở mọi dịch vụ, chuyển tiếp khi gọi nhau, ghi vào `order_events.request_id` | `test_gateway_echoes_request_id`, `test_request_id_flows_into_audit_events` |
| Danh bạ dịch vụ | Khả năng khám phá | `common/registry.py`, `GET /api/services`, bảng "Danh bạ dịch vụ" trên giao diện | `test_service_inventory_lists_layers_without_admin` |
| Gateway: connection pool theo vòng đời ứng dụng | Độ tin cậy | Kiểm thử phát hiện lỗi "Event loop is closed" khi client HTTP tạo ở mức module; chuyển vào `lifespan` | Toàn bộ `tests/test_gateway.py` |
| Quy tắc mã và định danh | Hợp đồng chuẩn hóa, dữ liệu gốc một nơi | `common/codes.py`: chuẩn hóa mã, kiểm tra GTIN, số chứng từ liên tục theo năm; catalog: cột `barcode`, `GET /items/lookup/{value}`, cấm đổi mã | `tests/test_codes.py` (15 kiểm thử) |
| Mô hình use case chuẩn hơn | Phân tích | Tác nhân trừu tượng, phân hệ theo dịch vụ, «include»/«extend», đặc tả fully dressed, ma trận truy vết | `docs/04-dac-ta-use-case.md`, 7 sơ đồ |

Bộ kiểm thử: **93 kiểm thử đạt** (`.venv/bin/python -m pytest -q`).

---

## 8. Lộ trình cải tiến tiếp

| Ưu tiên | Cải tiến | Giải quyết khoảng trống | Ghi chú |
|---|---|---|---|
| P1 | Transactional outbox + hàng đợi sự kiện (ví dụ `StockChanged`, `PurchaseOrderApproved`, `SalesOrderShipped`) | Liên kết lỏng, tự trị | Outbox chỉ đảm bảo giao "ít nhất một lần", nên bên nhận phải idempotent; khóa idempotent đã có là nền cho bước này |
| P1 | Mô hình đọc cho báo cáo (CQRS) nuôi bằng sự kiện | Báo cáo không phụ thuộc bốn dịch vụ khi chạy; bỏ giới hạn 500 chứng từ | Phụ thuộc P1 ở trên |
| P1 | Tách `partner-service` cho nhà cung cấp và khách hàng | Tái sử dụng, tránh lưu trùng đối tác | Đổi hợp đồng của purchasing và sales |
| P2 | Phiên bản trong đường dẫn (`/v1/...`) và kiểm thử hợp đồng giữa dịch vụ | Hợp đồng chuẩn hóa | Cho phép đổi hợp đồng mà không phá client cũ |
| P2 | Bộ nhớ đệm dữ liệu vật tư ở inventory, purchasing, sales | Tự trị | Đổi lại: có độ trễ khi vật tư bị ngừng dùng |
| P2 | Circuit breaker và giới hạn thời gian tổng ở gateway; giới hạn tốc độ đăng nhập | Chịu lỗi, bảo mật | |
| P2 | Thu hồi token hoặc token ngắn hạn + làm mới | Bảo mật | Hiện đổi vai trò phải chờ token cũ hết hạn |
| P3 | Log tập trung theo `X-Request-ID`, tracing (OpenTelemetry) | Vận hành | Mã theo dõi đã có sẵn |
| P3 | Service registry động khi chạy nhiều bản sao | Khả năng khám phá | Chưa cần ở quy mô một máy |
| P3 | Vai trò Kiểm kê viên với điều chỉnh tồn cần duyệt | Phân tách nhiệm vụ | Thêm phân hệ Kiểm kê, use case mới |

---

## 9. Kết luận

Hệ thống đã có cấu trúc hướng dịch vụ rõ: hai dịch vụ thực thể, ba dịch vụ tác vụ, hai dịch vụ tiện ích, phụ thuộc một chiều, dữ liệu riêng cho từng dịch vụ. Vòng này đưa ba nguyên tắc lên mức đạt (phi trạng thái, khả năng khám phá, khả năng kết hợp) bằng khóa idempotent, phiếu nhập bền vững, mã theo dõi và danh bạ dịch vụ. Hai nguyên tắc còn ở mức một phần là liên kết lỏng và tự trị, vì mọi luồng ghi vẫn gọi đồng bộ. Đây là việc nên làm tiếp theo, bắt đầu bằng transactional outbox.
