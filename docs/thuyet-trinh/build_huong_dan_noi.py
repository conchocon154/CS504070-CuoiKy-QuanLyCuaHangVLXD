"""Dựng hai tài liệu cho người thuyết trình:
  1. Hướng dẫn nói: mục tiêu bài, thông điệp chính, chia phần, cách nói, chỗ phải nói đúng, xử lý khi thiếu giờ, hỏi đáp.
  2. Nói gì ở từng slide: ảnh slide, mốc thời gian, chỗ chỉ vào, lời nói, câu chuyển sang slide sau.
Lời nói lấy từ speech.json (cùng nguồn với ghi chú trong .pptx).

Chạy:  python build_huong_dan_noi.py <thư mục ảnh slide s-01.png...> <file hướng dẫn .docx> <file từng slide .docx>
"""
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
SPEECH = json.loads((HERE / "speech.json").read_text(encoding="utf-8"))
IMG_DIR, OUT_GUIDE, OUT_SLIDES = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
WPM = 140
DARK, TEAL, GREY, AMBER, RED = (RGBColor(0x1F, 0x3B, 0x36), RGBColor(0x2F, 0x7D, 0x6D), RGBColor(0x55, 0x5F, 0x5C),
                                RGBColor(0x9A, 0x5B, 0x0F), RGBColor(0xB8, 0x48, 0x3A))
DANG, HUY = "Lê Minh Đăng", "Bùi Quang Huy"
SPLIT = 13  # đề xuất: Đăng nói slide 1..13 (tới quy trình xuất kho, giao hàng), Huy nói 14..26 (FEFO, Saga, chống giao nhầm, phân quyền, công cụ, kết quả)

PARTS = [("Đề tài", 1, 3), ("Vấn đề", 4, 5), ("Cách giải quyết", 6, 18), ("Công cụ và code", 19, 24), ("Kết quả", 25, 26)]

# Mỗi slide: (chỗ chỉ vào trên slide, câu chuyển sang slide sau)
CUES = [
    ("Tên đề tài, rồi tên hai thành viên.", "Trước hết, em nói đề tài là gì."),
    ("Khung tối \"Hệ thống làm gì\", sáu ô phạm vi, rồi dải năm phần ở dưới.", "Hệ thống này có những ai dùng?"),
    ("Sơ đồ use case bên trái, rồi ô màu cam \"Tách nhiệm vụ\".", "Vậy một kho thật đang gặp chuyện gì?"),
    ("Lần lượt sáu ô, đọc dòng chữ đỏ là hậu quả; dừng lâu ở ô \"Giao nhầm hàng, nhầm người\".", "Chia hệ thống thành nhiều dịch vụ thì còn sinh thêm khó khăn kỹ thuật."),
    ("Năm dòng bên trái, rồi ba con số 8, 6, 1 ở khung tối.", "Giờ là cách nhóm giải từng vấn đề."),
    ("Đọc theo hàng: cột vấn đề, cột cách giải, rồi chỉ tên hàm ở cột phải; dòng đầu và dòng \"Giao nhầm\".", "Bắt đầu từ dòng đầu: hàng hóa được định danh thế nào."),
    ("Bốn thẻ, chữ xanh là ví dụ thật; khung tối là các loại số do máy cấp.", "Một đơn mua đi tới mã hàng ra sao?"),
    ("Bảng bên phải từ trên xuống: hàng có sẵn, hàng mới XM-0002, gõ lại khác dấu ra KEO-0001; rồi khung cam.", "Hành trình đó nằm trong một quy trình chuẩn."),
    ("Cột \"Hệ thống\" của bảng: chỗ ghi \"Một phần\".", "Bước 6 và 7 nhìn từ phía các dịch vụ thì như sau."),
    ("Khung 422 ở đầu sơ đồ, vòng lặp từng dòng, rồi năm ý bên phải.", "Kết quả của bước nhận hàng là hai tờ chứng từ."),
    ("Số 50, 48, 2 trên biên bản; cột \"Thực nhập\" và tổng 8.060.000 trên phiếu.", "Đơn mua đổi trạng thái theo luật nào?"),
    ("Trạng thái PENDING_APPROVAL, vòng ORDERED quay về chính nó.", "Hàng đã vào kho, giờ tới chiều ra."),
    ("Cột \"Hệ thống\" của bảng, ô cam bước 2; rồi lưu đồ: bốn hình thoi là bốn chỗ kiểm, nhánh hoàn về kho.", "Phần tiếp theo, bạn Huy trình bày chi tiết xuất kho, giao hàng, rồi phân quyền, công cụ và kết quả."),
    ("Bảng hai lô, cột \"Lấy\": 12 và 38.", "Một đơn nhiều dòng thì xuất qua hai dịch vụ ra sao?"),
    ("Vòng loop \"từng vị trí đã quét\", khung break và ghi chú vàng về bù trừ.", "Xuất kho đúng rồi, nhưng giao tới tay khách sao cho không nhầm?"),
    ("Bốn thẻ từ trái sang phải, đọc dòng chữ đỏ ở mỗi thẻ; cuối cùng là dải tối \"Hoàn về kho\".", "Từ lúc khách đặt tới lúc xe đi, mỗi bước có giấy tờ in được."),
    ("Sáu ô theo số: đơn đặt hàng (chỗ khách ký), phiếu soạn (cột Lô phải lấy), phiếu xuất (lô, kệ), ô mã nhận hàng trên hóa đơn, QR trên nhãn, phiếu cho xe (ô Thu hộ, ô Không giao được).", "Ai được bấm những nút này?"),
    ("Khung code POLICY, dòng delivery-code chỉ cho BAN_HANG, rồi dòng đỏ 403.", "Phần bốn: các giải pháp trên được dựng bằng kiến trúc và công cụ gì."),
    ("Khối màu cam \"Quy trình nghiệp vụ\", dòng \"Tích hợp\" trong bảng.", "Áp khung đó vào đồ án thì ra tám dịch vụ này."),
    ("Ô gateway, ô shipping, mũi tên nét đứt shipping báo về sales, sáu DB ở đáy.", "Mã hàng nằm ở bảng nào trong các DB đó?"),
    ("Bảng bên phải: dòng mã vật tư, khóa tên, rồi dòng mã nhận hàng.", "Quy tắc cấp mã và kiểm mã được viết ở đâu?"),
    ("Hàm name_key và next_item_code trong khung code, rồi ba dòng đầu của bảng kết quả.", "Đây là toàn bộ công cụ nhóm dùng."),
    ("Dòng segno, dòng Prometheus; dòng Grafana, Docker có chữ \"chưa chạy thật\".", "Hệ thống chạy rồi thì theo dõi nó ra sao?"),
    ("Đường sum(up) tụt từ 8 xuống 7 trong vùng cam, vùng đỏ lỗi 5xx, rồi ảnh Target health DOWN.", "Cuối cùng là kết quả."),
    ("Số 149, cột \"Đã kiểm chứng\", rồi cột \"Tìm ra và đã sửa\".", "Bây giờ nhóm em demo trực tiếp. (Nếu không demo: chuyển thẳng sang slide 26.)"),
    ("Năm dòng tóm ý, rồi khung \"Hỏi đáp\".", "Mời thầy và các bạn đặt câu hỏi."),
]
assert len(CUES) == len(SPEECH)


def secs(text):
    return round(len(text.split()) / WPM * 60)


def shade(cell, fill):
    tc = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    tc.append(sh)


def no_borders(table):
    tbl = table._tbl
    pr = tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "nil")
        b.append(e)
    pr.append(b)


def new_doc(title, sub):
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(1.8)
        s.left_margin, s.right_margin = Cm(2.2), Cm(2)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(12.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.space_after = Pt(5)
    st.paragraph_format.line_spacing = 1.2
    for name, size in (("Title", 21), ("Heading 1", 15.5), ("Heading 2", 13.5)):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.bold, s.font.color.rgb = "Times New Roman", Pt(size), True, DARK
        rf = s.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(attr), None)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(attr), "Times New Roman")
    doc.add_paragraph(title, style="Title")
    p = doc.add_paragraph()
    r = p.add_run(sub)
    r.italic, r.font.color.rgb = True, GREY
    return doc


def footer(doc, text):
    f = doc.sections[0].footer.paragraphs[0]
    f.text = text
    f.alignment = WD_ALIGN_PARAGRAPH.CENTER
    f.runs[0].font.size = Pt(9)


def label(doc, head, body, color=DARK):
    p = doc.add_paragraph()
    r = p.add_run(head + " ")
    r.bold, r.font.color.rgb = True, color
    p.add_run(body)
    return p


def table(doc, rows, widths):
    t = doc.add_table(rows=0, cols=len(widths))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, val in enumerate(row):
            cells[j].text = val
            for r in cells[j].paragraphs[0].runs:
                r.font.size = Pt(11)
                if i == 0:
                    r.bold, r.font.color.rgb = True, RGBColor(0xFF, 0xFF, 0xFF)
            if i == 0:
                shade(cells[j], "1F3B36")
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
    for j, w in enumerate(widths):
        t.columns[j].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def speaker(n):
    return DANG if n <= SPLIT else HUY


# ---------------- 1. Hướng dẫn nói ----------------
def build_guide():
    doc = new_doc("Hướng dẫn nói: Quản lý cửa hàng vật liệu xây dựng (phiên bản 2)",
                  f"{DANG} (520K0108), {HUY} (523V0002) · Môn 504070 · đi kèm file slide {len(SPEECH)} trang và kịch bản nói")
    total = sum(secs(s["text"]) for s in SPEECH)

    doc.add_paragraph("Bài nói để làm gì", style="Heading 1")
    doc.add_paragraph(
        "Bài trả lời lần lượt năm chuyện: đề tài là gì, vấn đề đặt ra là gì, nhóm giải quyết ra sao, bằng công cụ và code nào, "
        "và kết quả tới đâu. Mỗi slide chỉ mang một ý. Tiêu đề slide đã là câu kết luận của slide đó, nên người nói không cần "
        "đọc lại tiêu đề mà đi thẳng vào phần giải thích.")
    doc.add_paragraph(
        "Trọng tâm là quản lý mã hàng. Nếu thầy chỉ nhớ được hai điều sau buổi này, đó nên là slide 8: người không gõ mã, máy cấp "
        "mã và chặn mã trùng, rồi nhận hàng gắn hàng thật vào mã đó kèm lô, hạn, kệ; và slide 16: giao hàng phải qua bốn chốt kiểm.")

    doc.add_paragraph("Ba câu cần nói thật rõ", style="Heading 2")
    for x in ("Hàng mới thì máy cấp mã theo nhóm; gõ lại cùng món khác dấu thì nhận ra mã cũ. Mã không đổi, không dùng lại. Dòng đơn chỉ lưu item_id.",
              "Một nhóm hàng trên kệ được định danh bằng kho, mã vật tư, lô, kệ, kèm nhà cung cấp và ngày nhập; lúc giao thì quét đúng lô đó, quét nhãn kiện, khách đọc mã nhận hàng.",
              "Mọi số liệu trên slide lấy từ lần chạy thật ngày 02/12/2026, có 149 test tự động đạt."):
        doc.add_paragraph(x, style="List Number")

    doc.add_paragraph("Chia phần và thời lượng", style="Heading 1")
    doc.add_paragraph(
        f"Lời nói dài khoảng {round(total / 60)} phút ở tốc độ {WPM} tiếng mỗi phút. Tính cả chỗ ngừng và chuyển người thì khoảng "
        "25 phút, demo thêm 10 tới 12 phút (bản rút gọn 6 phút). Cách chia dưới đây là đề xuất để hai người nói gần bằng nhau; nhóm đổi được tùy ý.")
    rows = [("Phần", "Slide", "Người nói (đề xuất)", "Thời gian", "Bắt đầu ở phút")]
    start = 0
    for name, a, b in PARTS:
        dur = sum(secs(SPEECH[i - 1]["text"]) for i in range(a, b + 1))
        who = speaker(a) if speaker(a) == speaker(b) else f"{speaker(a)} tới slide {SPLIT}, {speaker(b)} từ slide {SPLIT + 1}"
        rows.append((name, f"{a}–{b}", who, f"{dur // 60}:{dur % 60:02d}", f"{start // 60}:{start % 60:02d}"))
        start += dur
    rows.append(("Demo (tùy chọn)", "sau 25", f"{HUY} nói, {DANG} thao tác máy", "6–12 phút", "—"))
    table(doc, rows, (3.4, 1.7, 6.4, 2.2, 2.8))
    doc.add_paragraph(
        f"Chỗ trao lượt là cuối slide {SPLIT}. Người đang nói chốt bằng câu: \"Phần tiếp theo, bạn Huy trình bày chi tiết xuất kho, "
        f"giao hàng, rồi phân quyền, công cụ và kết quả.\" Người nhận lượt bước lên, không cần chào lại, nói luôn ý của slide {SPLIT + 1}.")

    doc.add_paragraph("Cách nói", style="Heading 1")
    for head, body in (
        ("Đừng đọc slide.", "Slide đã có chữ. Người nói giải thích vì sao, chỉ vào chỗ đang nói. File \"Nói gì ở từng slide\" ghi sẵn chỗ chỉ vào cho mỗi trang."),
        ("Đọc chậm ở số liệu.", "Các con số 50, 48, 2, 12 và 38, mã PO-2026-00001, XM-0002, KN, PN là bằng chứng. Ngừng nửa giây trước và sau mỗi con số."),
        ("Mã đọc chậm, tách từng phần.", "XM-PCB40 tách thành XM và PCB40. PN-2026-00001 nói là \"phiếu nhập số 1 năm 2026\" thay vì đọc cả dãy số không."),
        ("Mỗi slide kết bằng câu chuyển.", "Câu chuyển nối slide này với slide sau, để thầy thấy mạch vấn đề, giải pháp, công cụ chứ không phải một chuỗi slide rời."),
        ("Xưng hô.", "Nói \"nhóm em\" khi nói về việc đã làm, \"em\" khi người đang nói tự giải thích. Không dùng \"chúng ta\"."),
        ("Giữ giờ.", "Một người cầm điện thoại bấm giờ, giơ tay ra hiệu khi tới mốc phút 12 (trao lượt) và phút 21 (sang phần kết quả)."),
    ):
        label(doc, head, body)

    doc.add_paragraph("Những chỗ phải nói đúng, không nói quá", style="Heading 1")
    doc.add_paragraph("Thầy hay hỏi vặn đúng các chỗ này. Nói đúng như dưới đây là đủ.")
    for head, body in (
        ("Docker:", "đã có file cấu hình, chưa build và chạy container thật. Phần chạy thật làm ở máy local, cổng 9100 tới 9107."),
        ("Giám sát:", "Prometheus chạy thật trên máy, cài bằng Homebrew. Grafana CHƯA cài trên máy demo, chỉ có cấu hình trong bản Docker. Thử tắt dịch vụ làm trên bộ chạy thử kéo 5 giây một lần; bản demo kéo 15 giây. Chưa có cảnh báo tự động."),
        ("Vận chuyển:", "hãng vận chuyển trong demo là mô phỏng. GHN có môi trường thử thật nhưng nhóm chưa nối. Xe DEMO-… là dữ liệu mẫu, loại xe lấy theo trang Đội xe của Thuận Thành Phong, không có biển số thật."),
        ("Hóa đơn:", "là bản in nội bộ, không thay hóa đơn điện tử theo Nghị định 123/2020, sửa bởi Nghị định 70/2025."),
        ("Mẫu chứng từ:", "mẫu 01-VT, 03-VT in ra là tham khảo theo Thông tư 99/2025, doanh nghiệp được tự điều chỉnh mẫu."),
        ("Mã vạch 893:", "hệ thống chỉ kiểm độ dài và chữ số kiểm tra, tức là bắt lỗi gõ hoặc quét nhầm, chứ không chứng minh mã đã đăng ký với GS1. Dữ liệu demo dùng dải 20 tới 29 dành cho mã nội bộ."),
        ("Xi măng XM-PCB40:", "trong dữ liệu demo không có mã vạch, nên khi nói về xi măng thì nói \"gõ mã\", còn ví dụ quét mã vạch là ốc vít OC-M6."),
        ("Quy trình xuất kho:", "đơn bán đã có phiếu soạn và phiếu xuất kho kiêm giao hàng 02-VT. Phiếu đề nghị xuất có duyệt cho công trình nội bộ thì chưa làm."),
        ("Lỗi gateway:", "nhóm tự tìm ra khi chạy thật ngày 02/12/2026 và đã sửa, có test. Nói thẳng, đây là điểm cộng chứ không phải điểm trừ."),
        ("Nhiều người cùng lúc:", "chống vượt tồn bằng khóa ghi BEGIN IMMEDIATE, mới kiểm bằng thiết kế và test tuần tự, chưa có test tải."),
    ):
        label(doc, head, body, RED)

    doc.add_paragraph("Khi thiếu hoặc thừa giờ", style="Heading 1")
    doc.add_paragraph(
        "Thiếu giờ thì nói lướt bốn slide, mỗi slide một câu: slide 12 (\"đơn mua chỉ đổi trạng thái theo luật trong sơ đồ\"), slide 19 "
        "(\"đồ án lấp đủ chín lớp, chi tiết trong bảng\"), slide 21 (\"mỗi loại mã có một bảng và một ràng buộc riêng\") và slide 23 "
        "(\"công cụ liệt kê trong bảng\"). Tiết kiệm được khoảng ba phút. Không cắt slide 7, 8, 13, 16, 22, 25: đó là phần trả lời trực "
        "tiếp câu hỏi về mã hàng và giao hàng.")
    doc.add_paragraph(
        "Thừa giờ thì demo, theo file Hướng dẫn demo. Máy ở lớp không chạy được thì dùng slide 11 và 17 (ảnh chứng từ thật), slide 16, "
        "21, 23 và 24 (kết quả chạy thật) và nói rõ đó là kết quả đã chạy trước.")

    doc.add_paragraph("Hỏi đáp", style="Heading 1")
    doc.add_paragraph(
        "Trả lời ngắn, bắt đầu bằng câu trả lời rồi mới giải thích. Câu nào chưa làm thì nói chưa làm. Cần sơ đồ rõ chữ thì mở "
        "phụ lục ở cuối file slide: A quy trình nhập kho, B nhận hàng, C kiến trúc, D dữ liệu, E hành trình mã hàng, F kiểm mã, "
        "G Docker, H FEFO, I giám sát, J bốn chốt giao hàng, K dữ liệu bán và giao hàng, L use case bán hàng, M use case vận chuyển, N quy trình xuất kho, giao hàng. Câu hỏi về mã hàng, dữ liệu và code do người nói phần đó trả lời trước.")
    table(doc, [
        ("Câu hỏi hay gặp", "Trả lời một câu", "Mở"),
        ("Đơn hàng thành mã sản phẩm thế nào?", "Mỗi dòng trỏ tới một mã: có sẵn thì chọn, hàng mới thì máy cấp; nhận hàng gắn lô, hạn, kệ, KN, PN.", "Slide 8, phụ lục E"),
        ("Gõ tên hàng hai kiểu thì có hai mã không?", "Không; so tên + ĐVT bỏ dấu, trùng thì dùng mã cũ hoặc báo 409.", "Slide 22"),
        ("Mã lưu ở đâu, sao biết là hàng nào?", "items.code, items.barcode ở catalog, UNIQUE; nơi khác chỉ lưu item_id.", "Slide 21"),
        ("Sao không cho đổi mã?", "Mã đã in lên nhãn và chứng từ; tạo sai thì ngừng dùng rồi tạo mã mới.", "Slide 22"),
        ("Xuất kho, giao hàng gồm những bước nào?", "Tám bước: lập, gửi đơn, phiếu soạn, soạn có quét, xuất Saga, dán nhãn kiện, giao có mã, hoàn kho nếu hỏng.", "Slide 13, phụ lục N"),
        ("Tài xế cầm giấy gì khi đi giao?", "Phiếu giao cho xe: người nhận, địa chỉ, kiện, hàng, thu hộ (gồm thuế), ô ký; xe chở nhiều đơn thì in bảng kê chuyến. Kèm phiếu xuất 02-VT để khách ký.", "Slide 17"),
        ("Thuế GTGT tính thế nào?", "Giá lưu chưa thuế. Hàng 10% được giảm còn 8% đến hết 31/12/2026 theo NQ 204/2025; thép, cát (kim loại, khai khoáng) giữ 10%. Tính theo ngày xuất kho.", "Slide 17"),
        ("Làm sao không giao nhầm?", "Bốn chốt: soạn có quét, xuất đúng lô, quét nhãn kiện lên xe, mã nhận hàng; hỏng thì hoàn kho.", "Slide 16, phụ lục J"),
        ("Hàng hỏng thì sao?", "Ghi không đạt kèm lý do; chỉ phần đạt vào kho; đơn chờ giao bù.", "Slide 10, 11"),
        ("FEFO khác FIFO?", "FEFO lấy lô hết hạn trước; hàng không có hạn thì quay về FIFO.", "Slide 14"),
        ("Mạng lỗi giữa chừng?", "Phiếu chờ có khóa; gửi lại đúng khóa thì kho trả chứng từ cũ.", "Slide 10, 14"),
        ("Bỏ qua gateway được không?", "Không; dịch vụ kiểm lại cùng bảng quyền, trả 401 hoặc 403.", "Slide 18"),
        ("Sao không dùng ESB?", "Tám dịch vụ gọi nhau bằng REST, gateway đủ làm lớp tích hợp.", "Slide 19"),
        ("Bảng nào lưu việc giao hàng?", "sales giữ đơn, phiếu soạn, lô đã xuất, mã nhận hàng; shipping giữ xe, vận đơn, kiện, hành trình.", "Phụ lục K"),
        ("Giám sát thế nào?", "Mỗi dịch vụ mở /metrics, Prometheus kéo 15 giây một lần; tắt một dịch vụ thì up về 0.", "Slide 24, phụ lục I"),
    ], (5.0, 8.6, 2.9))
    doc.add_paragraph("Các câu hỏi và cách trả lời dài hơn nằm ở cuối file Kịch bản nói.")

    doc.add_paragraph("Việc cần làm trước buổi", style="Heading 1")
    for x in ("Tập nói trọn bài hai lần, bấm giờ, tập cả chỗ trao lượt.",
              "Chạy bash scripts/reset_demo.sh trên máy trình chiếu nếu có demo.",
              "Mở slide bằng LibreOffice Impress, bấm F5; với hai màn hình thì màn hình người nói hiện ghi chú.",
              "In một bản file \"Nói gì ở từng slide\" cho mỗi người, một bản Hướng dẫn demo, bộ sơ đồ khổ lớn nếu cần.",
              "Tắt thông báo Zalo, Messenger trên máy trình chiếu. Sạc đầy pin, mang dây chuyển HDMI."):
        doc.add_paragraph(x, style="List Bullet")
    footer(doc, "Hướng dẫn nói · Quản lý cửa hàng vật liệu xây dựng v2 · Môn 504070")
    doc.save(OUT_GUIDE)
    print("OK", OUT_GUIDE)


# ---------------- 2. Nói gì ở từng slide ----------------
def build_slides():
    doc = new_doc("Nói gì ở từng slide: Quản lý cửa hàng vật liệu xây dựng (phiên bản 2)",
                  f"{DANG} (520K0108), {HUY} (523V0002) · Môn 504070 · mỗi slide: ảnh, mốc thời gian, chỗ chỉ vào, lời nói, câu chuyển")
    p = doc.add_paragraph()
    p.add_run("Cách dùng: ").bold = True
    p.add_run("in ra cầm khi nói, hoặc đọc lúc tập. Lời nói không cần thuộc từng chữ; giữ đúng ý và đúng số liệu. "
              f"Người nói ghi theo cách chia đề xuất: {DANG} slide 1 tới {SPLIT}, {HUY} slide {SPLIT + 1} tới {len(SPEECH)}.")
    elapsed = 0
    for n, (s, (cue, nxt)) in enumerate(zip(SPEECH, CUES), 1):
        sec = secs(s["text"])
        part = next(name for name, a, b in PARTS if a <= n <= b)
        if n > 1:
            doc.add_page_break() if n % 2 == 1 else None
        doc.add_paragraph(f"Slide {n}. {s['title']}", style="Heading 2")
        t = doc.add_table(rows=1, cols=2)
        no_borders(t)
        left, right = t.rows[0].cells
        left.width, right.width = Cm(7.4), Cm(9.4)
        img = IMG_DIR / f"s-{n:02d}.png"
        left.paragraphs[0].add_run().add_picture(str(img), width=Cm(7.2))
        info = right.paragraphs[0]
        r = info.add_run(f"Phần: {part}\nNgười nói: {speaker(n)}\nBắt đầu ở phút {elapsed // 60}:{elapsed % 60:02d} · nói khoảng {sec} giây")
        r.font.size, r.font.color.rgb = Pt(11), TEAL
        cp = right.add_paragraph()
        rr = cp.add_run("Chỉ vào: ")
        rr.bold, rr.font.color.rgb, rr.font.size = True, AMBER, Pt(11.5)
        cp.add_run(cue).font.size = Pt(11.5)
        elapsed += sec
        for para in s["text"].split("\n\n"):
            doc.add_paragraph(para)
        np_ = doc.add_paragraph()
        rr = np_.add_run("Chuyển: ")
        rr.bold, rr.font.color.rgb = True, AMBER
        r2 = np_.add_run(nxt)
        r2.italic = True
    footer(doc, "Nói gì ở từng slide · Quản lý cửa hàng vật liệu xây dựng v2 · Môn 504070")
    doc.save(OUT_SLIDES)
    print("OK", OUT_SLIDES)


build_guide()
build_slides()
