"""Dựng tài liệu "Bộ quy trình chuẩn nhập, xuất kho" từ một nguồn nội dung, ra hai định dạng:
docs/06-quy-trinh-nhap-kho-chuan.md (đọc trong repo) và một file .docx (để in).

Chạy:  python docs/tools/build_quy_trinh.py <đường dẫn .docx>
"""
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
MD_OUT = ROOT / "docs" / "06-quy-trinh-nhap-kho-chuan.md"
TITLE = "Bộ quy trình chuẩn nhập, xuất kho trên kiến trúc SOA"
SUB = "Hệ thống quản lý cửa hàng vật liệu xây dựng, phiên bản 2 · Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002) · Môn 504070"

# Mỗi khối: (loại, nội dung). Loại: h1, h2, p, bullets, steps, table, note
C = []
h1 = lambda t: C.append(("h1", t))
h2 = lambda t: C.append(("h2", t))
p = lambda t: C.append(("p", t))
bullets = lambda *xs: C.append(("bullets", list(xs)))
table = lambda head, *rows: C.append(("table", (head, list(rows))))
note = lambda t: C.append(("note", t))
image = lambda f, cap: C.append(("image", (f, cap)))
IMG = ROOT / "docs" / "diagrams" / "out"

p("Tài liệu này gom bốn việc thường bị hỏi khi trình bày đồ án: nhập kho thế nào cho đúng, xuất kho và giao hàng "
  "sao cho không nhầm, làm sao biết hàng trong kho là hàng gì, và các bước đó chạy trên những dịch vụ nào. Mỗi bước ghi rõ hệ thống đã làm "
  "hay còn làm ngoài hệ thống, để khi bị hỏi không phải nói quá.")
note("Ký hiệu cột \"Hệ thống\": Có = phần mềm đã làm và có kiểm thử; Ngoài = người làm trên giấy hoặc ngoài phần mềm; "
     "Một phần = phần mềm ghi nhận kết quả nhưng việc chính do người làm.")

# ------------------------------------------------------------------
h1("1. Căn cứ")
p("Chứng từ kho dựa theo Phụ lục I của Thông tư 99/2025/TT-BTC (áp dụng từ 01/01/2026): phiếu nhập kho mẫu 01-VT, "
  "phiếu xuất kho mẫu 02-VT, biên bản kiểm nghiệm vật tư, công cụ, sản phẩm, hàng hóa mẫu 03-VT. Theo các trang tư vấn, "
  "Điều 9 của Thông tư cho doanh nghiệp tham khảo các mẫu này và được tự thiết kế lại cho phù hợp, nên mẫu in của hệ thống "
  "ghi là \"tham khảo\". Cần đối chiếu văn bản gốc trước khi dùng cho sổ sách thật.")
p("Biên bản kiểm nghiệm dùng để xác định số lượng, quy cách, chất lượng hàng trước khi nhập kho. Hàng không thuộc diện "
  "phải kiểm nghiệm nhưng khi nhận thấy lệch nhiều so với hóa đơn thì vẫn phải lập biên bản. Hệ thống chọn cách chặt hơn: "
  "lần nhận hàng nào cũng có biên bản, kể cả khi mọi thứ khớp.")
p("Các bước tiếp nhận, đối chiếu chứng từ, kiểm tra, cất hàng lấy từ hướng dẫn thực hành của các nhà cung cấp phần mềm kho "
  "(Shopify, ShipBob, MISA). Đây là kinh nghiệm thực hành, không phải tiêu chuẩn bắt buộc. Mã vạch theo GS1; mã quốc gia "
  "của Việt Nam là 893, doanh nghiệp đăng ký mã doanh nghiệp với GS1 Việt Nam theo Thông tư 10/2020/TT-BKHCN.")

# ------------------------------------------------------------------
h1("2. Vai trò")
table(["Vai trò", "Việc trong quy trình", "Không được làm"],
      ["MUA_HANG (nhân viên mua hàng)", "Lập đơn mua, xác nhận đơn, hủy đơn chưa nhận", "Nhập kho, tự duyệt đơn vượt hạn mức"],
      ["QUAN_LY (quản lý)", "Duyệt hoặc từ chối đơn vượt hạn mức 10 triệu đồng", "Lập đơn, nhập kho"],
      ["THU_KHO (thủ kho)", "Kiểm nghiệm, nhận hàng, ghi lô, hạn dùng, vị trí kệ, in chứng từ", "Lập đơn mua"],
      ["KE_TOAN (kế toán)", "Xem báo cáo, đối chiếu hóa đơn với phiếu nhập", "Ghi dữ liệu kho"],
      ["Người giao hàng (bên nhà cung cấp)", "Giao hàng, ký biên bản và phiếu nhập", "Không có tài khoản"],
      ["BAN_HANG (bán hàng)", "Lập, gửi đơn bán; xem và báo khách mã nhận hàng; mở khóa mã bị khóa", "Soạn hàng, xuất kho"],
      ["THU_KHO trong quy trình xuất", "Lập phiếu soạn, soạn có quét, xuất kho, lập vận đơn, quét nhãn kiện, nhập lại hàng hoàn", "Xem mã nhận hàng"],
      ["Tài xế, hãng vận chuyển", "Chở hàng, nhận mã từ người nhận để báo giao thành công", "Không có tài khoản; không biết mã trước"],
      ["Người nhận hàng", "Đọc mã nhận hàng 6 số, ký phiếu xuất; tra cứu vận đơn công khai", "Không đăng nhập"])
p("Nguyên tắc tách nhiệm vụ: người đặt hàng, người duyệt và người xác nhận đã nhận hàng là ba người khác nhau. Một người "
  "không thể vừa đặt vừa tự khai đã nhận một đơn. Quyền được ghi trong một bảng POLICY duy nhất, áp ở cả gateway và từng dịch vụ.")

# ------------------------------------------------------------------
h1("3. Quy trình nhập kho chuẩn (QT-NK-01)")
p("Phạm vi: hàng mua của nhà cung cấp theo đơn mua. Nhập lẻ ngoài đơn (trả lại, điều chuyển, tồn đầu kỳ) dùng chức năng "
  "nhập kho trực tiếp, vẫn phải ghi số chứng từ, lô và hạn dùng nếu có.")
table(["Bước", "Việc làm", "Người làm", "Dịch vụ, API", "Chứng từ, kết quả", "Hệ thống"],
      ["1. Lập đơn mua", "Chọn nhà cung cấp, kho nhận, vật tư, số lượng. Hệ thống kiểm tra vật tư còn dùng, kho có thật, lấy giá tham chiếu",
       "MUA_HANG", "purchasing POST /orders → catalog, inventory", "Đơn PO-2026-00001, trạng thái DRAFT", "Có"],
      ["2. Xác nhận, duyệt", "Xác nhận đơn. Tổng tiền trên hạn mức thì chờ quản lý duyệt",
       "MUA_HANG, QUAN_LY", "purchasing /confirm, /approve, /reject", "ORDERED hoặc PENDING_APPROVAL → ORDERED / REJECTED", "Có"],
      ["3. Chuẩn bị nhận", "Thủ kho xem đơn chờ nhận, chuẩn bị chỗ trống trên kệ, hẹn lịch giao",
       "THU_KHO", "purchasing GET /orders?status=ORDERED", "Danh sách đơn chờ nhận", "Một phần"],
      ["4. Tiếp nhận, đối chiếu chứng từ", "So phiếu giao hàng, hóa đơn của nhà cung cấp với đơn mua: đúng nhà cung cấp, đúng mặt hàng, số lượng",
       "THU_KHO", "Xem đơn trên giao diện", "Ghi người giao hàng vào biên bản", "Một phần"],
      ["5. Xác định đúng hàng", "Quét mã vạch hoặc gõ mã vật tư để tra ra đúng một vật tư; kiểm tra chữ số kiểm tra GS1",
       "THU_KHO", "catalog GET /items/lookup/{mã}", "Mã, tên, đơn vị, có theo dõi lô hay không", "Có"],
      ["6. Kiểm nghiệm", "Đếm số thực giao; tách số đạt và không đạt, ghi lý do. Hàng có hạn dùng ghi số lô, hạn dùng; lô đã hết hạn là không đạt",
       "THU_KHO", "purchasing POST /orders/{id}/receive", "Biên bản kiểm nghiệm KN-2026-00001 (mẫu 03-VT)", "Có"],
      ["7. Nhập kho phần đạt", "Chỉ số đạt được cộng vào tồn, dưới một số phiếu nhập. Mỗi dòng lưu phiếu chờ trước khi gọi kho, kèm khóa chống ghi trùng",
       "Hệ thống", "purchasing → inventory POST /movements/receive (Idempotency-Key)", "Phiếu nhập kho PN-2026-00001 (mẫu 01-VT); tồn theo kho và theo lô", "Có"],
      ["8. Cất hàng", "Đưa hàng lên kệ đã ghi ở bước 6",
       "THU_KHO", "Vị trí kệ lưu trong stock_lots", "Tồn theo lô, hạn dùng, vị trí kệ", "Một phần"],
      ["9. Xử lý hàng không đạt", "Trả lại nhà cung cấp; dòng đơn vẫn mở để giao bù. Đơn tự chuyển RECEIVED khi nhận đủ số đạt",
       "THU_KHO, MUA_HANG", "Biên bản ghi lý do; đơn giữ ORDERED", "Biên bản là căn cứ khiếu nại", "Một phần"],
      ["10. Ký, lưu, chuyển kế toán", "In biên bản và phiếu nhập, ký đủ các bên; kế toán đối chiếu với hóa đơn và hạch toán",
       "THU_KHO, KE_TOAN", "purchasing GET /inspections/{số}/print, /receiving-notes/{số}/print", "Bộ chứng từ giấy có chữ ký", "Một phần"])

h2("Quy tắc kiểm soát trong quy trình")
bullets(
    "Không nhận quá số còn lại của dòng đơn: hệ thống trả 422 trước khi ghi bất cứ thứ gì.",
    "Có hàng không đạt thì bắt buộc ghi lý do. Không đạt hết thì vẫn có biên bản nhưng không có phiếu nhập.",
    "Vật tư đánh dấu theo dõi lô (ví dụ xi măng) phải có số lô và hạn dùng; thiếu thì trả 422.",
    "Lô đã hết hạn không được nhập. Một số lô chỉ có một hạn dùng; ghi hạn khác cho cùng lô thì trả 409.",
    "Kho ngừng phản hồi giữa chừng: phiếu giữ trạng thái chờ, lần nhận sau gửi lại đúng khóa cũ, kho không cộng tồn hai lần.",
    "Mọi bước ghi vào nhật ký đơn (order_events): ai làm, lúc nào, mã theo dõi request_id.",
)

# ------------------------------------------------------------------
h1("4. Quy trình xuất kho, giao hàng chuẩn (QT-XK-01)")
p("Phạm vi: hàng bán theo đơn bán, giao bằng xe của công ty, gửi hãng vận chuyển hoặc khách tự tới lấy. Mục tiêu chính là không "
  "giao nhầm: nhầm hàng, nhầm lô, nhầm kiện, nhầm người nhận. Phiếu xuất kho theo mẫu 02-VT của Thông tư 99/2025/TT-BTC, in kiêm "
  "phiếu giao hàng.")
image("24-quy-trinh-giao-hang.png", "Hình 20. Lưu đồ quy trình xuất kho, giao hàng chuẩn, chia theo người làm")
table(["Bước", "Việc làm", "Người làm", "Dịch vụ, API", "Chứng từ, kết quả", "Hệ thống"],
      ["1. Lập đơn bán", "Chọn khách, vật tư, số lượng, cách giao. Khách cần thì chỉ định nhà cung cấp, ngày nhập, số lô",
       "BAN_HANG", "sales POST /orders → catalog, inventory; GET /orders/{id}/print", "Đơn SO-2026-00001 (DRAFT); đơn đặt hàng in cho khách ký", "Có"],
      ["2. Gửi đơn, duyệt", "Gửi đơn cho kho. Phiếu đề nghị xuất có duyệt cho công trình nội bộ chưa có",
       "BAN_HANG, QUAN_LY", "sales POST /orders/{id}/submit", "SUBMITTED; cảnh báo dòng thiếu tồn", "Một phần"],
      ["3. Lập phiếu soạn", "Kho chọn lô, kệ theo FEFO trong phạm vi nguồn khách chỉ định; lô hết hạn bị loại; chưa trừ tồn",
       "THU_KHO", "sales POST /orders/{id}/pick → inventory /stock/plan", "Phiếu soạn SH-2026-00001, xếp theo kệ", "Có"],
      ["4. Soạn hàng có quét", "Quét mã hoặc mã vạch, gõ số lô trên bao, số lượng. Hàng lạ, sai lô, lấy dư bị chặn kèm chỉ dẫn lô, kệ đúng",
       "THU_KHO", "sales POST /orders/{id}/pick/scan", "Đủ mọi vị trí thì PICKED", "Có"],
      ["5. Xuất kho (Saga)", "Xuất đúng lô, kệ đã quét, mỗi vị trí một lệnh có khóa chống ghi trùng. Lỗi giữa chừng thì nhập bù các lệnh đã xuất",
       "THU_KHO", "sales POST /orders/{id}/ship → inventory /movements/issue", "Phiếu xuất PX (02-VT), hóa đơn HD, mã nhận hàng 6 số; SHIPPED", "Có"],
      ["6. Đóng kiện, dán nhãn, lên xe", "Mỗi kiện một nhãn QR <vận đơn>-K<i>. Quét đủ nhãn mới xuất phát hoặc bàn giao hãng; nhãn của đơn khác bị chặn",
       "THU_KHO, tài xế", "shipping /shipments, /labels/print, /trip-sheet/print, /shipments/{mã}/scan", "Vận đơn TG… hoặc SIM…, nhãn kiện, phiếu giao cho xe (VD-), bảng kê chuyến xe", "Có"],
      ["7. Giao, ký nhận", "Người nhận đọc mã 6 số (chỉ bán hàng xem, báo riêng cho khách); sai 5 lần thì khóa. Người nhận ký phiếu xuất",
       "Tài xế, người nhận", "shipping /status DELIVERED → sales /delivery-code/check, /deliver", "Đơn giao xong; phiếu 02-VT có chữ ký", "Có"],
      ["8. Giao không thành công", "Giao lại, hoặc hoàn về kho: nhập lại đúng lô, kệ, nhà cung cấp, ngày nhập đã xuất",
       "THU_KHO", "shipping RETURNED → sales POST /orders/{id}/return", "Phiếu HK-2026-00001; đơn không tính doanh thu", "Có"],
      ["9. Đối chiếu, hạch toán", "Kế toán đối chiếu hóa đơn, phiếu xuất đã ký, phiếu hoàn",
       "KE_TOAN", "reporting (báo cáo)", "Bộ chứng từ giấy", "Ngoài"])

h2("Quy tắc kiểm soát trong quy trình")
bullets(
    "Chưa soạn đủ thì không xuất kho (SALES_REQUIRE_PICKING=1, mặc định bật).",
    "Xuất đúng lô đã quét; lô đó bị lấy mất giữa chừng thì hoàn tác và trả 409, không tự lấy lô khác thay vào.",
    "Thiếu kiện thì xe không xuất phát, hãng không nhận hàng; nhãn của vận đơn khác bị chặn và báo kiện đó thuộc đơn nào.",
    "Mã nhận hàng không trả qua API đơn bán, shipping không lưu mã; báo giao thành công phải kèm mã người nhận đọc.",
    "Hoàn về kho có khóa chống ghi trùng theo từng dòng: shipping báo lại nhiều lần cũng không nhập kho hai lần.",
    "Mọi bước ghi vào nhật ký đơn bán (order_events) và hành trình vận đơn (shipment_events).",
)
note("Hãng vận chuyển trong demo là mô phỏng. GHN có môi trường thử thật, chưa nối. Hóa đơn HD là bản in nội bộ, không thay hóa "
     "đơn điện tử theo Nghị định 123/2020/NĐ-CP sửa đổi bởi Nghị định 70/2025/NĐ-CP. Xe DEMO-… là dữ liệu mẫu, không có biển số thật.")

# ------------------------------------------------------------------
h1("5. Làm sao biết hàng hóa là gì")
p("Hệ thống trả lời câu hỏi này bằng bốn lớp định danh, từ chung đến riêng.")
table(["Lớp", "Ví dụ", "Trả lời câu hỏi", "Nơi lưu"],
      ["Mã vật tư (SKU)", "XM-PCB40, XM-0001", "Đây là mặt hàng nào, quy cách nào", "catalog.items.code, duy nhất, không đổi; hàng mới máy tự cấp"],
      ["Mã vạch GS1 (GTIN)", "893xxxxxxxxxC hoặc 20xxxxxxxxxxC", "Quét bao bì ra đúng mặt hàng", "catalog.items.barcode, kiểm tra chữ số cuối"],
      ["Số lô và hạn dùng", "L2612, hạn 2027-04-30", "Bao này thuộc đợt nhập nào, còn dùng được không", "inventory.stock_lots, movement_lots"],
      ["Vị trí kệ", "B-02-01 (dãy B, kệ 02, ô 01)", "Hàng đang nằm ở đâu trong kho", "inventory.stock_lots.bin"])
p("Mã vật tư đặt ở mức biến thể: thép phi 10 và phi 12 là hai mã; cùng hàng nhưng khác đơn vị tính cũng là hai mã. "
  "Hàng mới thì người không đặt mã: catalog đoán nhóm từ tên (xi măng ra XM, keo ra KEO) và cấp số kế tiếp của nhóm, "
  "sau khi so tên cộng đơn vị tính đã bỏ dấu để không cấp mã thứ hai cho cùng một món. "
  "Mã không đổi sau khi tạo và không dùng lại, vì đã in lên nhãn và chứng từ. Các dịch vụ khác chỉ lưu khóa nội bộ item_id, "
  "nên catalog là nơi duy nhất trả lời mã nào là hàng nào.")
p("Mã vạch GTIN-13 của hàng Việt Nam bắt đầu bằng 893, tiếp theo là mã doanh nghiệp do GS1 Việt Nam cấp, mã mặt hàng do "
  "doanh nghiệp tự đặt, cuối cùng là chữ số kiểm tra tính theo Mod 10. Hàng không có mã vạch (cát, đá, thép cuộn) dùng nhãn "
  "nội bộ dải tiền tố 20–29 của GS1, không trùng hàng bán lẻ. Chữ số kiểm tra đúng chỉ chứng minh mã được đọc đúng, không "
  "chứng minh mã đã đăng ký.")
p("Truy ngược một bao hàng: quét mã → vật tư → số lô trên bao → phiếu nhập PN nào → biên bản KN nào → đơn mua PO nào → nhà "
  "cung cấp nào, ai kiểm, ngày nào. Truy xuôi: lô đó đã xuất cho đơn bán nào (bảng movement_lots).")
note("Chưa có: số serial cho từng thiết bị bảo hành, nhiều mã vạch cho một vật tư, in nhãn mã vạch, kiểm kê định kỳ (mẫu 05-VT).")

# ------------------------------------------------------------------
h1("6. Quy trình nằm ở đâu trong kiến trúc SOA")
p("Khung tham chiếu SOA của The Open Group chia một giải pháp SOA thành chín lớp: năm lớp theo chiều ngang (hệ thống vận hành, "
  "thành phần dịch vụ, dịch vụ, quy trình nghiệp vụ, bên dùng dịch vụ) và bốn lớp hỗ trợ cắt ngang (tích hợp, chất lượng dịch vụ, "
  "thông tin, quản trị). Lớp quy trình nghiệp vụ ghép các dịch vụ thành một chuỗi bước phục vụ mục tiêu nghiệp vụ, nên quy trình "
  "nhập kho ở trên chính là lớp này.")
table(["Lớp", "Trong đồ án"],
      ["Bên dùng dịch vụ (Consumer)", "Giao diện web một trang, thư viện Python client, trang in chứng từ"],
      ["Quy trình nghiệp vụ (Business Process)", "Nhận hàng có kiểm nghiệm (purchasing), giao hàng theo Saga (sales), báo cáo (reporting)"],
      ["Dịch vụ (Services)", "8 dịch vụ REST, mỗi dịch vụ có hợp đồng OpenAPI ở /docs"],
      ["Thành phần dịch vụ (Service Components)", "Mã FastAPI của từng dịch vụ, thư viện dùng chung common/"],
      ["Hệ thống vận hành (Operational Systems)", "SQLite riêng cho mỗi dịch vụ, uvicorn, Docker Compose"],
      ["Tích hợp (Integration)", "API Gateway: một cửa vào, định tuyến, kiểm tra quyền. Không dùng ESB"],
      ["Chất lượng dịch vụ (QoS)", "JWT, bảng POLICY, Idempotency-Key, request_id, token dịch vụ, Prometheus"],
      ["Thông tin (Information)", "Mỗi dịch vụ sở hữu dữ liệu của mình; quy tắc mã và số chứng từ dùng chung"],
      ["Quản trị (Governance)", "Danh bạ dịch vụ /api/services, phiên bản dịch vụ, bảng quyền một nơi"])
p("Điều phối hay phối hợp: điều phối (orchestration) có một bên trung tâm gọi lần lượt các dịch vụ; phối hợp (choreography) "
  "không có trung tâm, mỗi dịch vụ phản ứng với sự kiện. Đồ án dùng điều phối: purchasing điều phối việc nhận hàng, sales điều "
  "phối Saga giao hàng. Cách này dễ theo dõi từng bước, đổi lại purchasing và sales phải chờ catalog, inventory trả lời. "
  "Chuyển sang phối hợp cần thêm hàng đợi tin nhắn, ghi ở phần hướng phát triển.")

# ------------------------------------------------------------------
h1("7. Kiểm chứng")
p("Bộ kiểm thử tự động có 144 test, chạy lại đạt ngày 08/12/2026. Phần nhập kho có các test: kiểm nghiệm tách đạt và "
  "không đạt, bắt buộc lý do, bắt buộc lô và hạn dùng, chặn lô hết hạn, một lô một hạn, xuất theo FEFO, không xuất lô hết hạn, "
  "phiếu nhập và biên bản in ra đúng nội dung. Phần xuất kho, giao hàng có các test: soạn hàng chặn hàng lạ, sai lô, lấy dư; "
  "chưa soạn đủ thì không xuất; Saga hoàn tác khi một lệnh lỗi; nhãn kiện của vận đơn khác bị chặn, thiếu kiện không xuất phát; "
  "sai mã nhận hàng không giao, sai 5 lần khóa; hoàn về kho nhập lại đúng lô, không nhập trùng. Phần in có các test: đơn đặt hàng "
  "in từ lúc nháp tới lúc hủy; phiếu giao cho xe có đủ người nhận, kiện, hàng, thu hộ, không có mã nhận hàng, chỉ thủ kho và bán hàng in được; "
  "bảng kê chuyến xe bỏ vận đơn đã giao xong.")
p("Chạy thật qua gateway: đơn mua 50 bao xi măng và 10 khối cát; nhận 48 bao đạt, 2 bao rách; hệ thống lập biên bản "
  "KN-2026-00001, phiếu nhập PN-2026-00001 tổng 8.060.000 đồng; tồn có lô L2612 ở kệ B-02-01; nhận xi măng không ghi lô bị "
  "trả 422; xuất 50 bao thì kho lấy lô có hạn trước rồi mới tới lô không ghi hạn.")
p("Chạy thật phần giao hàng trên bộ dữ liệu tạm ngày 02/12/2026: quét lô DK-2026 cho XM-PCB40 bị chặn, hệ thống chỉ phải lấy lô "
  "L2612 ở kệ B-02-01; quét nhãn TG202600001-K1 cho vận đơn của đơn khác bị chặn; giao hỏng rồi hoàn về kho thì OC-M6 từ 120 "
  "lên 130, phiếu HK-2026-00001.")

h1("Nguồn tham khảo")
bullets(
    "Thư Viện Pháp Luật: Mẫu 01-VT phiếu nhập kho theo Thông tư 99 (thuvienphapluat.vn); Mẫu 02-VT phiếu xuất kho.",
    "MISA AMIS: Mẫu chứng từ kế toán theo Thông tư 99/2025/TT-BTC (amis.misa.vn/251419); quy trình nhập, xuất kho.",
    "Kế toán Lê Ánh: Biên bản kiểm nghiệm vật tư 03-VT, mục đích và trường hợp phải lập (ketoanleanh.edu.vn).",
    "Shopify, ShipBob, Mintsoft, AccountingTools: các bước nhận hàng, đối chiếu đơn mua với phiếu giao, kiểm tra, cất hàng.",
    "The Open Group: SOA Reference Architecture, tổng quan các lớp, lớp quy trình nghiệp vụ, lớp dịch vụ (opengroup.org/soa/source-book/soa_refarch).",
    "MuleSoft: Service orchestration and SOA; Springer Encyclopedia of Database Systems: service choreography.",
    "GS1: cách tính chữ số kiểm tra; Thông tư 10/2020/TT-BKHCN về mã số, mã vạch; mã quốc gia Việt Nam 893.",
)
note("Các nguồn về quy trình kho là blog của nhà cung cấp phần mềm, chỉ coi là kinh nghiệm thực hành. Thông tin về Thông tư 99 "
     "lấy qua trang tư vấn, cần đối chiếu văn bản gốc.")


# ======================= xuất Markdown =======================
def to_md() -> str:
    out = [f"# {TITLE}", "", f"*{SUB}*", ""]
    for kind, v in C:
        if kind == "h1":
            out += ["---", "", f"## {v}", ""]
        elif kind == "h2":
            out += [f"### {v}", ""]
        elif kind == "p":
            out += [v, ""]
        elif kind == "note":
            out += [f"> {v}", ""]
        elif kind == "bullets":
            out += [f"- {x}" for x in v] + [""]
        elif kind == "image":
            out += [f"![{v[1]}](diagrams/out/{v[0]})", "", f"*{v[1]}*", ""]
        elif kind == "table":
            head, rows = v
            out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            out += ["| " + " | ".join(r) + " |" for r in rows] + [""]
    return "\n".join(out)


# ======================= xuất Word =======================
DARK = RGBColor(0x1F, 0x3B, 0x36)
# Độ rộng cột (cm) theo số cột; khổ A4 trừ lề còn 16,5 cm
WIDTHS = {2: [5.5, 11.0], 3: [4.6, 6.6, 5.3], 4: [3.6, 4.4, 4.8, 3.7], 6: [2.2, 4.3, 2.6, 3.2, 2.8, 1.4]}
GREY = RGBColor(0x55, 0x5F, 0x5C)


def shade(cell, hex_fill):
    tcPr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def to_docx(path: str) -> None:
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(2)
        s.left_margin, s.right_margin = Cm(2.5), Cm(2)
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(13)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.line_spacing = 1.25
    for name, size in (("Title", 20), ("Heading 1", 15), ("Heading 2", 13.5)):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.bold = "Times New Roman", Pt(size), True
        s.font.color.rgb = DARK
        rf = s.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(attr), None)  # bỏ font theo theme, nếu không Word/LibreOffice dùng Calibri Light
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(attr), "Times New Roman")

    doc.add_paragraph(TITLE, style="Title")
    r = doc.add_paragraph().add_run(SUB)
    r.italic, r.font.size, r.font.color.rgb = True, Pt(11), GREY
    for kind, v in C:
        if kind == "h1":
            doc.add_paragraph(v, style="Heading 1").paragraph_format.keep_with_next = True
        elif kind == "h2":
            doc.add_paragraph(v, style="Heading 2").paragraph_format.keep_with_next = True
        elif kind == "p":
            doc.add_paragraph(v).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif kind == "note":
            run = doc.add_paragraph().add_run(v)
            run.italic, run.font.size, run.font.color.rgb = True, Pt(11.5), GREY
        elif kind == "bullets":
            for x in v:
                doc.add_paragraph(x, style="List Bullet")
        elif kind == "image":
            pic = doc.add_paragraph()
            pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic.paragraph_format.keep_with_next = True
            pic.add_run().add_picture(str(IMG / v[0]), height=Cm(21))
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = cap.add_run(v[1])
            r.italic, r.font.size, r.font.color.rgb = True, Pt(11), GREY
        elif kind == "table":
            head, rows = v
            t = doc.add_table(rows=1, cols=len(head))
            t.style = "Table Grid"
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            small = Pt(10.5 if len(head) >= 5 else 11.5)
            for i, h in enumerate(head):
                cell = t.rows[0].cells[i]
                cell.text = ""
                run = cell.paragraphs[0].add_run(h)
                run.bold, run.font.size = True, small
                shade(cell, "DCEBE7")
            for row in rows:
                cells = t.add_row().cells
                for i, val in enumerate(row):
                    cells[i].text = ""
                    run = cells[i].paragraphs[0].add_run(val)
                    run.font.size = small
                    if i == 0:
                        run.bold = True
            widths = WIDTHS.get(len(head))
            if widths:
                t.autofit = False
                for i, w in enumerate(widths):  # LibreOffice đọc độ rộng ở tblGrid, Word đọc ở từng ô
                    t.columns[i].width = Cm(w)
                for row in t.rows:
                    for i, w in enumerate(widths):
                        row.cells[i].width = Cm(w)
            # Hàng tiêu đề lặp lại khi bảng sang trang
            trPr = t.rows[0]._tr.get_or_add_trPr()
            el = OxmlElement("w:tblHeader")
            el.set(qn("w:val"), "true")
            trPr.append(el)
            doc.add_paragraph()
    footer = doc.sections[0].footer.paragraphs[0]
    footer.text = "Bộ quy trình chuẩn nhập, xuất kho · Quản lý cửa hàng vật liệu xây dựng v2 · Môn 504070"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.runs[0].font.size = Pt(9)
    doc.save(path)


if __name__ == "__main__":
    MD_OUT.write_text(to_md(), encoding="utf-8")
    print("OK", MD_OUT)
    if len(sys.argv) > 1:
        to_docx(sys.argv[1])
        print("OK", sys.argv[1])
