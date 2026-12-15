# Quản lý cửa hàng vật liệu xây dựng

Đồ án cuối kỳ môn Kiến trúc hướng dịch vụ (504070). Nhóm 26-6: Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002).

Phần mềm quản lý một cửa hàng vật liệu xây dựng, viết theo kiến trúc microservices: 8 service FastAPI đứng sau một API Gateway, mỗi service giữ cơ sở dữ liệu SQLite riêng. Hệ thống đi trọn vòng nghiệp vụ của cửa hàng, từ lập đơn mua, nhận hàng có kiểm nghiệm, nhập kho theo lô và kệ, tới bán hàng, soạn hàng có quét mã, giao bằng xe và in chứng từ có thuế GTGT.

![Kiến trúc hệ thống](docs/thuyet-trinh/img/10-kien-truc.png)

**Dữ liệu trong repo là hư cấu.** Tên khách, nhà cung cấp, số điện thoại, biển số xe đều là mẫu để trình diễn. Đây là bản demo phục vụ môn học, chưa dùng để vận hành kinh doanh thật.

## Làm được gì

| Phân hệ | Chức năng chính |
|---|---|
| Tài khoản | Đăng nhập JWT, 6 vai trò (quản lý, thủ kho, mua hàng, bán hàng, kế toán, admin), ma trận quyền áp ở cả gateway lẫn từng service |
| Danh mục | Mã vật tư tự sinh theo nhóm (XM-0001, DAY-0001...), chống trùng theo tên và mã vạch, kiểm tra mã vạch GTIN theo GS1 |
| Mua hàng | Đơn mua, duyệt khi vượt hạn mức, nhận hàng có biên bản kiểm nghiệm (mẫu 03-VT), phiếu nhập kho (mẫu 01-VT) |
| Kho | Tồn theo kho, mã, lô, kệ, nhà cung cấp, ngày nhập; xuất theo hạn dùng gần nhất trước (FEFO); khóa idempotent chống ghi trùng |
| Bán hàng | Đơn bán, giao hàng theo Saga có bù trừ, soạn hàng có quét, mã nhận hàng 6 số, hoàn kho khi giao không thành |
| Vận chuyển | Tự giao bằng xe, bàn giao hãng (mô phỏng), khách tự lấy; nhãn kiện QR, quét đủ kiện mới cho xe chạy; trang tra cứu vận đơn công khai |
| Chứng từ | In đơn đặt hàng, phiếu soạn, phiếu xuất, hóa đơn bán hàng, phiếu giao cho xe, bảng kê chuyến xe; số tiền bằng chữ |
| Thuế GTGT | Thuế suất 0/5/10% theo mặt hàng, giảm còn 8% đến hết 31/12/2026 theo NQ 204/2025/QH15, chốt theo ngày xuất kho |
| Báo cáo | Tổng quan, vòng quay hàng, doanh thu và lợi nhuận gộp (chưa thuế), tồn thấp |
| Giám sát | Prometheus thu chỉ số từng service, Grafana dashboard (trong Docker Compose) |

<p align="center">
  <img src="docs/thuyet-trinh/img/chung-tu-hoa-don.png" width="48%" alt="Hóa đơn bán hàng có thuế GTGT theo từng mức">
  <img src="docs/thuyet-trinh/img/chung-tu-phieu-xe.png" width="48%" alt="Phiếu giao hàng cho xe">
</p>

## Chạy nhanh

Cần Python 3.13.

```bash
git clone https://github.com/conchocon154/CS504070-CuoiKy-QuanLyCuaHangVLXD.git
cd CS504070-CuoiKy-QuanLyCuaHangVLXD
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt

./scripts/start_all.sh                 # 8 service chạy nền, cổng 9100–9107
.venv/bin/python scripts/seed.py       # nạp dữ liệu demo, chạy lại vẫn an toàn
```

Mở http://127.0.0.1:9100, đăng nhập bằng một tài khoản ở mục 2. Dừng bằng `./scripts/stop_all.sh`. Chạy kiểm thử: `.venv/bin/python -m pytest -q`.

## Tài liệu

- [docs/02-phan-tich-chuyen-sau.md](docs/02-phan-tich-chuyen-sau.md): vai trò, Saga, công thức báo cáo, bảo mật, hạn chế
- [docs/03-phan-tich-thiet-ke-huong-dich-vu.md](docs/03-phan-tich-thiet-ke-huong-dich-vu.md): phân lớp dịch vụ, đánh giá theo 8 nguyên tắc SOA, lộ trình cải tiến
- [docs/04-dac-ta-use-case.md](docs/04-dac-ta-use-case.md): 40 use case, đặc tả chi tiết, ma trận truy vết use case → dịch vụ
- [docs/05-quan-ly-ma-va-dinh-danh.md](docs/05-quan-ly-ma-va-dinh-danh.md): quy tắc mã vật tư, mã vạch, số chứng từ
- [docs/06-quy-trinh-nhap-kho-chuan.md](docs/06-quy-trinh-nhap-kho-chuan.md): quy trình nhận hàng và nhập kho
- Bản PDF ở `docs/pdf/`. Sơ đồ (kiến trúc, ERD, use case, Saga, quy trình) ở `docs/diagrams/out/`, nguồn Mermaid ở `docs/diagrams/src/`
- Mã dựng slide thuyết trình và kịch bản nói ở `docs/thuyet-trinh/`

## 1. Kiến trúc

| Service | Cổng | Vai trò | Cơ sở dữ liệu |
|---|---|---|---|
| API Gateway | 9100 | Cửa vào duy nhất, kiểm tra JWT và quyền theo endpoint, giao diện web, `/api/docs` | — |
| auth | 9104 | Đăng nhập, cấp JWT có vai trò, danh sách vai trò, tạo tài khoản | `auth.db` |
| catalog | 9101 | Danh mục vật tư | `catalog.db` |
| inventory | 9102 | Kho, tồn kho, nhập/xuất, cảnh báo tồn thấp | `inventory.db` |
| purchasing | 9103 | Nhà cung cấp, đơn mua, duyệt, nhận hàng | `purchasing.db` |
| sales | 9105 | Khách hàng, đơn bán, soạn hàng có quét, giao hàng theo Saga có bù trừ, hóa đơn, mã nhận hàng, hoàn kho | `sales.db` |
| shipping | 9107 | Vận đơn (tự giao bằng xe, hãng mô phỏng, khách tự lấy), nhãn kiện QR, quét lên xe, tra cứu công khai | `shipping.db` |
| reporting | 9106 | Báo cáo và phân tích, tổng hợp qua API các service | không có |
| Prometheus / Grafana | 9090 / 3000 | Giám sát (chỉ trong Docker Compose) | — |

Công nghệ: Python 3.13, FastAPI, SQLite (mỗi service một file), httpx, PyJWT, Docker Compose.

## 2. Vai trò và tài khoản demo

Tài khoản tổng: `admin` (mật khẩu mặc định `admin123` khi không có `.env`), vai trò `ADMIN`. ADMIN có mọi quyền và tạo được tài khoản, nên không liệt kê trong bảng dưới.

| Tài khoản | Mật khẩu demo | Vai trò | Làm được gì |
|---|---|---|---|
| `quanly` | `quanly123` | QUAN_LY | Duyệt hoặc từ chối đơn mua vượt hạn mức; xem báo cáo |
| `thukho` | `thukho123` | THU_KHO | Vật tư, kho, nhập/xuất, nhận hàng, giao đơn bán |
| `muahang` | `muahang123` | MUA_HANG | Nhà cung cấp, lập/xác nhận/hủy đơn mua |
| `banhang` | `banhang123` | BAN_HANG | Khách hàng, lập/gửi/hủy đơn bán |
| `ketoan` | `ketoan123` | KE_TOAN | Chỉ đọc báo cáo tài chính và phân tích |

Mật khẩu trên là giá trị mặc định khi không có `.env`, chỉ dùng để chạy thử trên máy. File `.env` không có trong repo. Trước khi mở hệ thống ra mạng, chép `.env.example` thành `.env`, đổi mật khẩu và đặt `JWT_SECRET` mới.

Ma trận quyền đầy đủ nằm trong `common/security.py` (biến `POLICY`, chỉ ghi vai trò nghiệp vụ), và được áp dụng cả ở gateway lẫn từng service.

## 3. Chạy local

Yêu cầu: Python 3.13.

```bash
cd CS504070-CuoiKy-QuanLyCuaHangVLXD
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt

./scripts/start_all.sh                 # khởi động 8 service ở nền (cổng 9100–9107)
.venv/bin/python scripts/seed.py       # nạp dữ liệu demo (chạy lại vẫn an toàn)
.venv/bin/python scripts/demo_flow.py  # chạy kịch bản: mỗi vai trò làm một phần việc
```

Mở giao diện: http://127.0.0.1:9100. Dừng hệ thống: `./scripts/stop_all.sh`.

Log nằm trong `logs/`, DB trong `data/`. Xóa thư mục `data/` để bắt đầu lại từ đầu.

## 4. Tích hợp qua API

Mọi lời gọi đi qua gateway `http://127.0.0.1:9100/api`. Mục lục: `/api/docs`. Danh bạ dịch vụ (lớp, năng lực, phụ thuộc, quyền, phiên bản, trạng thái): `/api/services`. Tài liệu OpenAPI của từng service nằm ở `http://127.0.0.1:910x/docs`.

Header dùng chung:
- `Authorization: Bearer <token>`: bắt buộc trừ đăng nhập.
- `X-Request-ID`: mã theo dõi. Gateway tự sinh nếu client không gửi, và trả lại trong phản hồi. Mã này được ghi vào log và nhật ký đơn hàng.
- `Idempotency-Key`: trên nhập/xuất kho. Gửi lại cùng khóa thì kho không ghi lần hai.

Quy tắc mã (chi tiết ở `docs/05-quan-ly-ma-va-dinh-danh.md`):
- Mã vật tư, kho, nhà cung cấp, khách hàng: chữ không dấu, số, `- _ .`, tự đổi chữ hoa, không trùng. Mã vật tư không đổi sau khi tạo.
- Mã vạch GTIN/EAN (tùy chọn) được kiểm tra chữ số cuối theo GS1.
- Tra đúng một vật tư theo mã hoặc mã vạch: `GET /api/catalog/items/lookup/{giá trị}`, hoặc `kho.lookup_item("OC-M6")`.
- Số đơn do hệ thống cấp: `PO-2026-00001`, `SO-2026-00001`.

Thư viện client đi kèm:

```python
from client.khovt_client import KhoClient

kho = KhoClient("http://127.0.0.1:9100/api")
kho.login("thukho", "thukho123")
print(kho.low_stock())
print(kho.sales_orders(status="SUBMITTED"))  # đơn bán đã gửi, chờ giao
```

Thao tác ghi kiểm tra vai trò như giao diện web. Ví dụ `thukho` gọi `create_sales_order` sẽ nhận lỗi 403.

Gọi báo cáo cần vai trò ADMIN, QUAN_LY hoặc KE_TOAN:

```python
kho.login("ketoan", "ketoan123")
print(kho.report("overview"))
print(kho.report("turnover", days=30))
```

## 4b. Giao hàng chống giao nhầm (bản 2.5)

Một đơn bán đi qua bốn lớp kiểm:

1. **Soạn hàng có quét.** `POST /orders/{id}/pick` lập phiếu soạn `SH-năm-số`: kho chọn lô theo hạn dùng gần nhất trước (FEFO), trong phạm vi nguồn hàng khách chỉ định, chưa trừ tồn. Người soạn quét mã vật tư (hoặc mã vạch), nhập số lô, số lượng (`POST /orders/{id}/pick/scan`). Hàng không có trong đơn, sai lô, lấy dư đều bị chặn, kèm chỉ dẫn lấy lô nào ở kệ nào. Chưa quét đủ thì `ship` trả 409. Xuất kho đi đúng các lô, kệ đã quét; lô đó không còn đủ thì Saga hoàn tác, không tự lấy lô khác thay vào.
2. **Nhãn kiện QR, quét lên xe.** Giao hàng ghi số kiện; mỗi kiện một nhãn `<mã vận đơn>-K<i>` in khổ 100×150 mm (`GET /shipments/{mã}/labels/print`). Phải quét đủ nhãn (`POST /shipments/{mã}/scan`) mới xuất phát hoặc bàn giao hãng được. Quét nhãn của vận đơn khác thì bị chặn và báo kiện đó thuộc đơn nào.
3. **Mã nhận hàng 6 số.** Xuất kho xong hệ thống sinh mã ngẫu nhiên. Chỉ bán hàng xem được (`GET /orders/{id}/delivery-code`, cũng in trên hóa đơn khi bán hàng in) để báo khách. Báo giao thành công phải có mã khách đọc; sai 5 lần thì khóa, bán hàng gọi khách xác minh rồi mở khóa. API đơn bán không trả mã này.
4. **Hoàn kho tự động.** Vận đơn chuyển sang "Hoàn về kho" thì shipping báo sales bằng token dịch vụ; sales nhập lại đúng lô, kệ, nhà cung cấp, ngày nhập đã xuất, chứng từ `HK-năm-số`, khóa idempotent theo từng dòng nên gọi lại không nhập trùng. Đơn hoàn không tính doanh thu. Khách tự lấy mà không tới thì thủ kho bấm Hoàn kho trên đơn.

Trang tra cứu công khai chỉ hiện các mốc đổi trạng thái; ghi chú nội bộ (quét kiện, chặn kiện lạ) không lộ ra ngoài.

## 4c. Thuế GTGT (bản 2.6)

Đơn giá trong hệ thống là giá **chưa thuế**. Mỗi vật tư có thuế suất gốc (`vat_rate`: 0, 5 hoặc 10) và cờ `vat_reducible`. Thuế suất áp dụng tính theo ngày trong `common/tax.py`:

| Nhóm hàng (dữ liệu demo) | Thuế suất gốc | Đến hết 31/12/2026 | Từ 01/01/2027 |
|---|---|---|---|
| Xi măng, dây điện, ống nhựa PVC, ốc vít thành phẩm | 10% | **8%** (giảm 2% theo NQ 204/2025/QH15, NĐ 174/2025/NĐ-CP) | 10% |
| Thép (sản phẩm kim loại), cát (sản phẩm khai khoáng) | 10% | 10% (Phụ lục I NĐ 174/2025, không được giảm) | 10% |

- Đơn đặt hàng tạm tính thuế theo ngày in. Hóa đơn và tiền thu hộ (COD) chốt theo **ngày xuất kho**: đơn đặt cuối năm 2026, xuất đầu năm 2027 thì tự về 10%.
- Hóa đơn và đơn đặt hàng in thêm cột thuế suất từng dòng, cộng tiền hàng và tiền thuế theo từng mức, tổng thanh toán, số tiền bằng chữ (đã gồm thuế), kèm dòng ghi chú căn cứ giảm thuế khi có hàng 8%.
- Thu hộ trên vận đơn và phiếu giao cho xe là tổng thanh toán đã gồm thuế.
- Doanh thu, lợi nhuận gộp trong báo cáo tính trên giá chưa thuế. Phiếu nhập kho ghi giá chưa thuế; thuế đầu vào được khấu trừ, không cộng vào giá nhập.
- Nếu Quốc hội gia hạn mức giảm, chỉ cần đổi `REDUCED_TO` trong `common/tax.py`. Biến `VAT_TODAY=YYYY-MM-DD` dùng để chạy thử ở một ngày khác.

Phân loại từng mã hàng theo Phụ lục I cần kế toán đối chiếu mã ngành của hàng thật. Sửa phân loại trên màn hình Vật tư (ô "Giảm 2% theo NQ 204/2025").

## 5. Cấu hình

Biến môi trường (đặt trong `.env`, xem `.env.example`):

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `JWT_SECRET` | giá trị mẫu | Khóa ký token. Phải đổi khi triển khai |
| `PO_APPROVAL_THRESHOLD` | 10000000 | Đơn mua có tổng tiền lớn hơn mức này phải được QUAN_LY duyệt |
| `SALES_MARKUP` | 0.2 | Giá bán mặc định = giá nhập tham chiếu × (1 + markup) |
| `DEMO_PASSWORD_<VAI_TRO>` | xem `.env.example` | Mật khẩu các tài khoản demo khi khởi tạo DB lần đầu |
| `SALES_REQUIRE_PICKING` | 1 | 1: phải soạn hàng và quét đủ mới xuất kho được; 0: giao thẳng theo FEFO (chỉ dùng cho kiểm thử cũ) |

## 6. Chạy bằng Docker Compose

Yêu cầu: Docker Desktop đang chạy.

```bash
cp .env.example .env     # rồi đổi JWT_SECRET và mật khẩu
docker compose up -d --build
```

Compose dựng 8 service và Prometheus, Grafana. Chỉ gateway (9100), Grafana (3000) và Prometheus (9090) được mở ra ngoài. Tunnel ngrok là tùy chọn: `docker compose --profile tunnel up -d`, cần `NGROK_AUTHTOKEN`.

**Lưu ý:** cấu hình Compose đã kiểm tra hợp lệ bằng `docker compose config`, nhưng chưa build và chạy image trong phiên làm việc này.

## 7. Kiểm thử

```bash
.venv/bin/python -m pytest -q
```

149 kiểm thử: thuế GTGT theo ngày và theo Phụ lục I, phân quyền (ADMIN là vai trò tổng), quy tắc mã và mã vạch, mã vật tư tự sinh, lô theo nguồn hàng, từng service, Saga giao hàng với bù trừ, soạn hàng có quét, nhãn kiện, mã nhận hàng, hoàn kho, vận chuyển, khóa idempotent, mã theo dõi, danh bạ dịch vụ, báo cáo, gateway. Kiểm thử tích hợp chạy nhiều service trong cùng tiến trình, định tuyến HTTP nội bộ qua `tests/conftest.py`.

## 8. Cấu trúc thư mục

```
auth_service/         đăng nhập, JWT, vai trò, tài khoản
catalog_service/      danh mục vật tư, mã tự sinh, thuế suất
inventory_service/    kho, tồn theo lô và kệ, nhập/xuất, FEFO
purchasing_service/   nhà cung cấp, đơn mua, duyệt, kiểm nghiệm, nhận hàng
sales_service/        khách hàng, đơn bán, soạn hàng, giao hàng (Saga), hóa đơn, hoàn kho
shipping_service/     vận đơn, nhãn kiện QR, phiếu giao cho xe, tra cứu công khai
reporting_service/    báo cáo và phân tích
gateway/              API gateway + giao diện web (gateway/static)
common/security.py    JWT và ma trận phân quyền dùng chung
common/codes.py       quy tắc mã, kiểm tra mã vạch GTIN, số chứng từ
common/tax.py         thuế suất GTGT theo ngày, cộng thuế theo từng mức
common/printing.py    khung in chứng từ, số tiền bằng chữ
common/registry.py    danh bạ dịch vụ
client/               thư viện client Python
scripts/              chạy/dừng, nạp dữ liệu demo, kịch bản demo, chạy online qua ngrok
tests/                pytest
docs/                 phân tích, đặc tả, sơ đồ, nguồn slide
monitoring/           Prometheus và Grafana
```

## Giới hạn

- Hóa đơn in ra là chứng từ nội bộ, không thay hóa đơn điện tử theo NĐ 123/2020/NĐ-CP (sửa đổi bởi NĐ 70/2025/NĐ-CP).
- Phân loại hàng được giảm thuế theo Phụ lục I NĐ 174/2025/NĐ-CP trong dữ liệu demo cần kế toán đối chiếu với mã ngành của hàng thật.
- Hãng vận chuyển (SIM) là mô phỏng, chưa nối API hãng thật.
- Cấu hình Docker Compose đã kiểm tra bằng `docker compose config`, chưa build và chạy image thật.
