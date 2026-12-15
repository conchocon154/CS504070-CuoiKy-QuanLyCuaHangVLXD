"""Dựng file bài nói .docx từ speech.json (cùng nguồn với ghi chú trong .pptx)."""
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).parent
OUT = sys.argv[1]
SPEECH = json.loads((HERE / "speech.json").read_text(encoding="utf-8"))
WPM = 140  # tiếng mỗi phút, nói chậm vừa phải
TEAL = RGBColor(0x2F, 0x7D, 0x6D)
DARK = RGBColor(0x1F, 0x3B, 0x36)
GREY = RGBColor(0x6B, 0x76, 0x72)

QA = [
    ("Một đơn hàng biến thành mã sản phẩm như thế nào?",
     "Mỗi dòng đơn mua phải trỏ tới đúng một mã. Hàng có sẵn thì chọn trong danh mục. Hàng chưa có thì mua hàng chỉ gõ tên và đơn "
     "vị tính; catalog so khóa tên bỏ dấu, có rồi thì dùng mã cũ, chưa có thì cấp mã theo nhóm, ví dụ 'Xi măng PCB30 bao 50 kg' "
     "thành XM-0002. Dòng đơn chỉ lưu item_id. Khi nhận hàng, thủ kho quét mã, ghi lô, hạn, kệ; hệ thống cấp KN và PN, inventory "
     "ghi một dòng tồn theo khóa (kho, mã vật tư, lô, kệ, nhà cung cấp, ngày nhập). Ví dụ PO-2026-00001 → KN-2026-00001, "
     "PN-2026-00001 → 48 bao XM-PCB40 lô L2612 ở kệ B-02-01."),
    ("Máy tự cấp mã thì sao biết không cấp hai mã cho một món?",
     "Trước khi cấp, catalog tính name_key: tên và đơn vị tính bỏ dấu, bỏ khoảng trắng. 'Xi măng PCB50' bao và 'xi mang  pcb50' "
     "Bao ra cùng một khóa, nên lần sau bị 409 kèm mã cũ XM-0001, hoặc trong đơn mua thì dùng lại mã cũ. Món khác quy cách, ví dụ "
     "PCB40 với PCB50, thì là mã khác. Số trong mã lấy từ bộ đếm từng nhóm, cấp trong cùng giao dịch ghi nên hai người tạo cùng lúc "
     "không trùng số."),
    ("Mã vật tư lưu ở đâu, sao biết mã đó là hàng nào?",
     "Mã vật tư và mã vạch nằm ở catalog.db, bảng items, đều có ràng buộc UNIQUE. Các dịch vụ khác chỉ lưu item_id. "
     "Khi nhập, xuất, đặt mua, dịch vụ hỏi lại catalog: không có trả 404, ngừng dùng trả 422. Ngoài thực địa thì quét mã vạch "
     "hoặc gõ mã, ô tra mã khớp tuyệt đối nên ra đúng một vật tư. Muốn biết bao nào thì xem số lô và vị trí kệ."),
    ("Sao không cho đổi mã vật tư, gõ sai thì làm sao?",
     "Mã đã in lên nhãn, đơn mua, phiếu nhập. Đổi mã làm giấy tờ cũ không khớp hệ thống nữa, nên PUT đổi mã bị 409. Mã tạo sai "
     "thì ngừng dùng mã đó (xóa mềm, active = 0) và tạo vật tư mới. Mã cũ giữ lại, không cấp cho hàng khác."),
    ("Mã vạch 893 có cần đăng ký không, hệ thống kiểm được gì?",
     "Mã đầu 893 là mã quốc gia Việt Nam do GS1 cấp cho doanh nghiệp đăng ký. Hệ thống chỉ kiểm độ dài và chữ số kiểm tra Mod 10, "
     "tức là bắt được lỗi đọc hoặc gõ nhầm, chứ không chứng minh mã đã đăng ký. Dữ liệu demo dùng dải 20 tới 29 dành cho mã nội bộ."),
    ("Hàng giao tới bị hỏng thì hệ thống xử lý thế nào?",
     "Thủ kho ghi số không đạt và lý do trong biên bản kiểm nghiệm. Chỉ số đạt được nhập kho. Dòng đơn vẫn mở để nhà cung cấp "
     "giao bù, đơn chỉ sang RECEIVED khi mọi dòng đủ số đạt. Biên bản là căn cứ khiếu nại nhà cung cấp."),
    ("FEFO khác FIFO thế nào, sao chọn FEFO?",
     "FIFO xuất lô nhập trước. FEFO xuất lô hết hạn trước, không nhất thiết là lô nhập trước. Xi măng, keo, sơn có hạn dùng nên "
     "FEFO hợp hơn. Lô không có hạn xếp sau, cùng hạn thì lô nhập trước ra trước, nên với hàng không có hạn thì FEFO quay về FIFO."),
    ("Mẫu 01-VT, 03-VT có bắt buộc theo đúng không?",
     "Theo các trang tư vấn, Điều 9 Thông tư 99/2025 cho doanh nghiệp tham khảo mẫu và được tự thiết kế lại. Nên mẫu in của nhóm "
     "ghi là tham khảo, giữ các thông tin chính: số phiếu, ngày, người giao, số theo chứng từ, số thực nhập, chữ ký."),
    ("Sao không dùng ESB như SOA truyền thống?",
     "Tám dịch vụ, gọi nhau bằng REST JSON, chưa cần chuyển đổi định dạng hay định tuyến phức tạp. API Gateway làm lớp tích hợp: "
     "một cửa vào, kiểm quyền, định tuyến. Thêm ESB lúc này là thêm một điểm phải vận hành mà chưa có lợi ích rõ."),
    ("Sao mỗi dịch vụ một DB mà không dùng chung?",
     "Để mỗi dịch vụ tự quyết định dữ liệu của mình. Cái giá là không có khóa ngoại giữa các DB, nên phải gọi API kiểm tra và giữ "
     "dữ liệu khớp bằng code: phiếu chờ có khóa idempotent khi nhận hàng, Saga có bù trừ khi giao hàng."),
    ("Catalog hoặc inventory ngừng chạy thì sao?",
     "Không sai, chỉ bị từ chối. Không hỏi được catalog thì trả 503, không ghi gì. Kho không phản hồi giữa lúc nhận hàng thì phiếu "
     "giữ PENDING, lần sau gửi lại đúng khóa cũ, kho không cộng tồn hai lần."),
    ("Gọi thẳng vào cổng dịch vụ, bỏ qua gateway thì sao?",
     "Vẫn bị chặn. Mỗi dịch vụ kiểm tra lại token và vai trò bằng cùng bảng POLICY với gateway. Thiếu token 401, sai vai trò 403."),
    ("Hai người xuất cùng một mặt hàng cùng lúc thì sao?",
     "Inventory mở giao dịch bằng BEGIN IMMEDIATE, khóa ghi trước khi đọc tồn. Người sau đợi người trước xong, đọc lại tồn và lô mới, "
     "không đủ thì nhận 409. Nhóm mới kiểm chứng bằng thiết kế và test tuần tự, chưa có test tải đồng thời."),
    ("Lỗi gateway nhóm tìm ra là gì?",
     "Khi chạy thật ngày 02/12/2026, gửi lại một lệnh xuất qua gateway với cùng Idempotency-Key thì kho không nhận ra, vì gateway "
     "chỉ chuyển tiếp token mà bỏ header khóa. Lần đó kho chặn được nhờ hết tồn, nhưng nếu còn tồn thì sẽ xuất hai lần. Nhóm sửa "
     "gateway/app.py để chuyển tiếp cả header khóa, thêm test, chạy lại thì kho trả chứng từ cũ. purchasing và sales gọi kho "
     "trực tiếp nên không bị ảnh hưởng."),
    ("Đã chạy bằng Docker chưa?",
     "Chưa. File compose đã kiểm tra cú pháp hợp lệ, nhưng chưa build và chạy container vì máy chưa bật Docker. Phần chạy thật "
     "nhóm làm ở local, tám dịch vụ trên cổng 9100 tới 9107, có 149 test đạt. Prometheus cũng chạy thật trên máy, cài bằng "
     "Homebrew. Grafana chỉ có cấu hình trong bản Docker, máy demo chưa cài."),
    ("Giám sát hệ thống thế nào, khác gì xem log?",
     "Mỗi dịch vụ gắn prometheus-fastapi-instrumentator nên tự mở /metrics: số request theo endpoint, mã trả về, độ trễ. Prometheus "
     "kéo số liệu của tám dịch vụ 15 giây một lần. Nhóm đã thử tắt reporting: Prometheus báo DOWN, số dịch vụ đang chạy từ 8 "
     "xuống 7, gateway trả 503 cho lời gọi báo cáo, các dịch vụ khác vẫn chạy. Log cho biết chuyện gì xảy ra với một yêu cầu; số "
     "liệu cho thấy cả hệ thống đang khỏe hay không. Chưa làm: Grafana trên máy demo, cảnh báo tự động qua tin nhắn."),
    ("Quy trình xuất kho, giao hàng chuẩn gồm những bước nào?",
     "Tám bước, vẽ ở Hình 20 (slide 13, phụ lục N). Bán hàng lập đơn bán và gửi đi. Thủ kho lập phiếu soạn SH, kho chọn lô, kệ theo "
     "FEFO nhưng chưa trừ tồn; thủ kho soạn có quét rồi xuất kho theo Saga, hệ thống cấp phiếu xuất 02-VT, hóa đơn HD và mã nhận "
     "hàng. Đóng kiện, dán nhãn QR, quét đủ kiện mới lên xe hoặc bàn giao hãng. Người nhận đọc đúng mã, ký phiếu xuất. Giao hỏng "
     "thì hoàn về kho, phiếu HK. Bước duyệt đề nghị xuất cho công trình nội bộ chưa làm."),
    ("Làm sao biết không giao nhầm hàng, nhầm người?",
     "Có bốn chốt. Soạn hàng phải quét mã và số lô, hàng lạ, sai lô, lấy dư bị chặn, chưa đủ thì không xuất kho. Xuất kho đi đúng lô "
     "đã quét, lô bị lấy mất thì hoàn tác. Mỗi kiện có nhãn QR, quét đủ mới xuất phát, nhãn của đơn khác bị chặn. Khách đọc mã nhận "
     "hàng 6 số thì người giao mới báo đã giao được; mã chỉ bán hàng xem, sai 5 lần thì khóa."),
    ("Giao không được thì hàng về kho thế nào?",
     "Vận đơn chuyển sang Hoàn về kho thì shipping báo sales bằng token dịch vụ. Sales nhập lại đúng lô, kệ, nhà cung cấp, ngày nhập "
     "đã xuất, cấp phiếu HK, khóa idempotent theo từng dòng nên báo lại nhiều lần cũng không nhập trùng. Đơn hoàn không tính doanh thu."),
    ("Hãng vận chuyển là thật hay giả?",
     "Là hãng mô phỏng, đi qua các bước như hãng thật để demo. GHN có môi trường thử thật, cần tài khoản riêng, nhóm chưa nối. Xe tự "
     "giao lấy loại xe theo trang Đội xe của Thuận Thành Phong; từng xe DEMO-… là dữ liệu mẫu, không có biển số thật."),
    ("SOA và microservices khác nhau thế nào?",
     "SOA là cách nhìn hệ thống thành các dịch vụ có hợp đồng rõ ràng, thường gắn với ESB và dịch vụ dùng chung cả doanh nghiệp. "
     "Microservices là một cách làm SOA cụ thể: dịch vụ nhỏ, mỗi dịch vụ một DB, triển khai độc lập. Đồ án theo hướng microservices "
     "nhưng phân lớp dịch vụ theo SOA: thực thể, tác vụ, tiện ích."),
    ("Khi giao hàng, ai được làm gì?",
     "Phân hệ Vận chuyển có chín use case (Hình 19). Thủ kho soạn hàng có quét, xuất kho, lập vận đơn, in và quét nhãn kiện, cập nhật "
     "hành trình. Bán hàng giữ mã nhận hàng 6 số: chỉ vai trò này xem được, thủ kho và tài xế không thấy. Báo giao thành công phải "
     "kèm mã người nhận đọc; shipping hỏi sales bằng token dịch vụ, không lưu mã. Người nhận hàng là tác nhân bên ngoài, không đăng "
     "nhập, chỉ tra cứu vận đơn với tên và số điện thoại đã che. Bảng dữ liệu của phần này xem phụ lục K (Hình 17)."),
    ("Thuế giá trị gia tăng tính thế nào?",
     "Đơn giá lưu trong hệ thống là giá chưa thuế. Mỗi vật tư có thuế suất gốc (0, 5 hoặc 10%) và cờ có được giảm hay không. Theo "
     "Nghị quyết 204/2025/QH15 và Nghị định 174/2025/NĐ-CP, hàng 10% được giảm còn 8% từ 01/7/2025 đến hết 31/12/2026, trừ hàng ở "
     "Phụ lục I như sản phẩm kim loại và sản phẩm khai khoáng. Vì vậy xi măng, dây điện, ống nhựa ghi 8%; thép, cát ghi 10%. Hóa đơn "
     "chốt thuế theo ngày xuất kho, nên đơn đặt cuối năm 2026 mà xuất đầu năm 2027 tự về 10%. Tiền thu hộ là tổng đã gồm thuế; doanh "
     "thu, lợi nhuận trong báo cáo vẫn tính trên giá chưa thuế. Phân loại từng mã hàng thật vẫn cần kế toán đối chiếu mã ngành."),
]


def set_font(doc):
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(13)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.line_spacing = 1.3
    for name, size in (("Title", 22), ("Heading 1", 16), ("Heading 2", 14)):
        s = doc.styles[name]
        s.font.name = "Times New Roman"
        s.font.size = Pt(size)
        s.font.color.rgb = DARK
        s.font.bold = True
        rf = s.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(attr), None)  # bỏ font theo theme, nếu không sẽ ra Calibri Light
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(attr), "Times New Roman")


def note(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic = True
    r.font.color.rgb = GREY
    r.font.size = Pt(11.5)
    return p


def main():
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)  # A4, mặc định python-docx là Letter
        s.top_margin = s.bottom_margin = Cm(2)
        s.left_margin = Cm(2.5)
        s.right_margin = Cm(2)
    set_font(doc)

    doc.add_paragraph("Kịch bản nói: Quản lý cửa hàng vật liệu xây dựng (phiên bản 2)", style="Title")
    words = sum(len(s["text"].split()) for s in SPEECH)
    note(doc, f"Đi kèm file Thuyet-trinh-quan-ly-cua-hang-vat-lieu-xay-dung.pptx. {len(SPEECH)} slide trình bày, khoảng {round(words / WPM)} phút nếu nói "
              f"{WPM} tiếng mỗi phút, cộng thời gian ngừng thì khoảng 25 phút. Mười bốn slide phụ lục ở cuối chỉ mở khi được hỏi.")
    doc.add_paragraph("Khung bài", style="Heading 2")
    for head, body in (
        ("Đề tài (slide 1–3): ", "bài nói về cái gì: phần mềm quản lý cửa hàng vật liệu xây dựng, tám dịch vụ, trọng tâm là quản lý mã hàng từ lúc mua tới lúc giao; sáu vai trò."),
        ("Vấn đề (slide 4–5): ", "sáu vấn đề ở kho thật, kể cả giao nhầm, và năm khó khăn khi chia nhiều dịch vụ."),
        ("Cách giải quyết (slide 6–18): ", "bảng vấn đề → cách giải → code, bốn lớp định danh, mã tự sinh và hành trình đơn mua thành hàng có mã, "
                                         "quy trình nhập kho, chứng từ, trạng thái đơn, quy trình xuất kho, giao hàng tám bước, FEFO, Saga, bốn chốt chống giao nhầm, chứng từ bán hàng, phân quyền."),
        ("Công cụ và code (slide 19–24): ", "khung SOA chín lớp, kiến trúc tám dịch vụ, mã nằm ở bảng nào, code cấp và kiểm mã, danh sách công cụ, giám sát bằng Prometheus."),
        ("Kết quả (slide 25–26): ", "149 test, chạy thật, lỗi đã tìm ra và sửa, phần chưa kiểm chứng, các ý chính."),
    ):
        p = doc.add_paragraph()
        r = p.add_run(head)
        r.bold = True
        p.add_run(body)
    note(doc, "Lời nói này cũng nằm trong phần ghi chú của từng slide. Trong LibreOffice Impress, bấm Trình chiếu (F5) với "
              "hai màn hình thì màn hình của người nói hiện ghi chú; muốn in ra giấy thì dùng chính file này.")
    note(doc, "Sinh viên thực hiện: Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002).")

    elapsed = 0
    for i, s in enumerate(SPEECH, 1):
        sec = round(len(s["text"].split()) / WPM * 60)
        m0, s0 = divmod(elapsed, 60)
        elapsed += sec
        doc.add_paragraph(f"Slide {i}. {s['title']}", style="Heading 2")
        meta = doc.add_paragraph()
        r = meta.add_run(f"Bắt đầu ở phút {m0}:{s0:02d} · nói khoảng {sec} giây")
        r.font.size = Pt(11)
        r.font.color.rgb = TEAL
        meta.paragraph_format.keep_with_next = True
        for para in s["text"].split("\n\n"):
            doc.add_paragraph(para)

    doc.add_page_break()
    doc.add_paragraph("Câu hỏi có thể gặp", style="Heading 1")
    note(doc, "Trả lời ngắn, đúng với những gì code đang làm. Câu nào chưa làm thì nói thẳng là chưa làm.")
    for q, a in QA:
        p = doc.add_paragraph()
        r = p.add_run(q)
        r.bold = True
        r.font.color.rgb = DARK
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        doc.add_paragraph(a)

    footer = doc.sections[0].footer.paragraphs[0]
    footer.text = "Kịch bản nói · Quản lý cửa hàng vật liệu xây dựng v2 · Môn 504070"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.runs[0].font.size = Pt(9)
    footer.runs[0].font.color.rgb = GREY
    doc.save(OUT)
    print("OK", OUT)


main()
