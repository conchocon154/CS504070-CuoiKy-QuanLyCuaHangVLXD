"""Dựng file hướng dẫn demo trực tiếp (.docx). Các thông báo ghi trong file lấy từ lần diễn tập ngày 02/12/2026
trên bộ dữ liệu vừa reset (scripts/reset_demo.sh), nên khớp chữ với giao diện.

Chạy:  python build_huong_dan_demo.py <file .docx ra>
"""
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = sys.argv[1]
DARK, TEAL, GREY, AMBER = RGBColor(0x1F, 0x3B, 0x36), RGBColor(0x2F, 0x7D, 0x6D), RGBColor(0x55, 0x5F, 0x5C), RGBColor(0x9A, 0x5B, 0x0F)
MONO = "Courier New"


def shade(cell, hex_fill):
    tc = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hex_fill)
    tc.append(sh)


def runs(p, text, size=None):
    """Đoạn có `mã` in font máy: các phần nằm giữa hai dấu ` được in Courier New."""
    for i, part in enumerate(text.split("`")):
        if not part:
            continue
        r = p.add_run(part)
        if i % 2:
            r.font.name = MONO
            r.font.color.rgb = TEAL
        if size:
            r.font.size = Pt(size)
    return p


def para(doc, text, style=None, italic=False, color=None, size=None, bold=False):
    p = doc.add_paragraph(style=style)
    runs(p, text, size)
    for r in p.runs:
        r.italic = r.italic or italic
        r.bold = r.bold or bold
        if color and r.font.name != MONO:
            r.font.color.rgb = color
    return p


def code(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.font.name = MONO
    r.font.size = Pt(10.5)
    r.font.color.rgb = DARK
    return p


def table(doc, rows, widths, head_fill="1F3B36", bold_first=True):
    t = doc.add_table(rows=0, cols=len(widths))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, val in enumerate(row):
            cells[j].text = ""
            runs(cells[j].paragraphs[0], val, 11)
            if i == 0:
                shade(cells[j], head_fill)
                for r in cells[j].paragraphs[0].runs:
                    r.bold = True
                    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            elif j == 0 and bold_first:
                for r in cells[j].paragraphs[0].runs:
                    r.bold = True
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
    for j, w in enumerate(widths):
        t.columns[j].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t


def step(doc, num, title, who, slide, actions, say):
    doc.add_paragraph(f"Bước {num}. {title}", style="Heading 2")
    meta = doc.add_paragraph()
    r = meta.add_run(f"Tài khoản: {who} · Khớp với {slide}")
    r.font.size, r.font.color.rgb = Pt(11), TEAL
    meta.paragraph_format.keep_with_next = True
    table(doc, [("Thao tác", "Màn hình hiện")] + actions, (8.3, 8.2), bold_first=False)
    p = doc.add_paragraph()
    r = p.add_run("Nói: ")
    r.bold, r.font.color.rgb = True, AMBER
    runs(p, say)
    for r in p.runs[1:]:
        r.italic = True


def main():
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(1.8)
        s.left_margin, s.right_margin = Cm(2.2), Cm(2)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(12.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.space_after = Pt(5)
    st.paragraph_format.line_spacing = 1.15
    for name, size in (("Title", 21), ("Heading 1", 15.5), ("Heading 2", 13.5)):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.bold, s.font.color.rgb = "Times New Roman", Pt(size), True, DARK
        rf = s.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(attr), None)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(attr), "Times New Roman")

    doc.add_paragraph("Hướng dẫn demo: Quản lý cửa hàng vật liệu xây dựng (phiên bản 2.5)", style="Title")
    para(doc, "Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002) · Môn 504070", italic=True, color=GREY)
    para(doc, "Demo chạy trên giao diện web của hệ thống, làm một mạch sau slide 25 (kết quả) và trước slide 26 (các ý chính). "
              "Mỗi bước ghi rõ slide liên quan. Mọi thông báo ghi trong cột \"Màn hình hiện\" lấy từ lần diễn tập chiều 02/12/2026 trên "
              "dữ liệu vừa reset, nên phải khớp từng chữ. Chỗ ghi <ngày> là ngày chạy reset; chỗ ghi <mã> là mã ngẫu nhiên mỗi lần khác.")

    doc.add_paragraph("Tóm tắt trên một trang", style="Heading 1")
    table(doc, [
        ("Bước", "Việc", "Tài khoản", "Slide", "Thời gian"),
        ("1", "Mã tự sinh, chặn trùng, mã vạch sai; nhập kho hàng mới", "thukho", "7, 8, 21", "1,5 phút"),
        ("2", "Nhận PO-2026-00001: kiểm nghiệm, KN, PN, in chứng từ", "thukho", "9–11", "1,5 phút"),
        ("3", "Xem tồn theo lô, hạn, kệ, nguồn hàng", "thukho", "8", "20 giây"),
        ("4", "Xuất 50 bao xi măng theo FEFO", "thukho", "13", "30 giây"),
        ("5", "Soạn SO-2026-00001: quét nhầm hàng, lấy dư bị chặn", "thukho", "15", "1 phút"),
        ("6", "Giao tự giao 2 kiện: PX, HD, vận đơn, in chứng từ", "thukho", "16", "40 giây"),
        ("7", "Nhãn kiện, quét lên xe, mã nhận hàng, tra cứu", "thukho, banhang", "15, 16", "2 phút"),
        ("8", "Hãng mô phỏng: kiện lạ bị chặn, giao hỏng, hoàn kho", "banhang, thukho", "15", "1,5 phút"),
        ("9", "Tùy chọn: Saga hoàn tác khi lô đã soạn bị lấy mất", "banhang, thukho", "14", "1,5 phút"),
        ("10", "Duyệt đơn vượt hạn mức; vai trò sai bị chặn", "quanly, muahang", "12, 17", "1 phút"),
        ("11", "Danh bạ dịch vụ, ma trận quyền", "bất kỳ", "19", "30 giây"),
        ("12", "Tùy chọn: Prometheus, tắt thử một dịch vụ", "không cần", "23", "1 phút"),
    ], (1.2, 8.3, 2.8, 1.6, 2.6))
    para(doc, "Bản rút gọn khoảng 6 phút: bước 1 (ba dòng đầu), 5, 6, 7. Bước 2 tới 4 bỏ được vì slide 9 tới 13 đã có ảnh, số liệu "
              "chạy thật. Bước 9 và 12 chỉ làm khi còn giờ hoặc thầy hỏi.", italic=True, color=GREY)

    doc.add_paragraph("Phần A. Chuẩn bị trước buổi thuyết trình", style="Heading 1")
    para(doc, "Làm trước ít nhất 30 phút, trên máy sẽ dùng để trình chiếu.")
    para(doc, "1. Mở Terminal, vào thư mục code rồi đưa dữ liệu demo về trạng thái chuẩn:", bold=True)
    code(doc, "cd ~/QuanLyKhoVatTu-v2\nbash scripts/reset_demo.sh\nbash scripts/monitor_start.sh")
    para(doc, "Script dừng các dịch vụ, cất dữ liệu cũ vào `data-backup/<ngày-giờ>/` (không xóa), chạy lại tám dịch vụ ở cổng "
              "9100 tới 9107 rồi nạp dữ liệu mẫu. Dòng cuối phải là `Sẵn sàng demo: http://127.0.0.1:9100`, phía trên có các dòng:")
    code(doc, "Đã tạo đơn mua nhỏ PO-2026-00001\nĐã tạo đơn mua lớn PO-2026-00002 (chờ QUAN_LY duyệt)\n"
              "Đã tạo đơn bán mẫu SO-2026-00001 (chờ giao)\nXe: DEMO-DK01 … Xe: DEMO-BEN01")
    para(doc, "`monitor_start.sh` bật Prometheus ở http://127.0.0.1:9090 và báo `[grafana] chưa cài … bỏ qua`: đúng như vậy, máy demo không có Grafana.")
    para(doc, "Nếu chạy từ file zip trên máy khác thì cài trước một lần:", bold=True)
    code(doc, "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt")
    para(doc, "2. Mở trình duyệt ở http://127.0.0.1:9100, đăng nhập thử `thukho`, rồi đăng xuất. Cho phép cửa sổ bật lên (pop-up) "
              "cho 127.0.0.1, vì nút in chứng từ, in nhãn và trang tra cứu mở ở cửa sổ mới. Các bước 7, 8 có hộp hỏi (tên người nhận, "
              "mã nhận hàng): trình duyệt phải cho hiện hộp thoại.")
    para(doc, "3. Trạng thái đầu cần thấy:")
    for x in ("Tab Mua hàng: `PO-2026-00001` ORDERED, dòng `XM-PCB40: 0/50 CAT-VANG: 0/10`, 8.250.000 đ; `PO-2026-00002` PENDING_APPROVAL, 19.000.000 đ.",
              "Tab Kho & tồn kho, bảng tồn theo lô: `XM-PCB40` lô `DK-2026`, hạn 2027-01-31, kệ `A-01-01`, 12 bao.",
              "Tab Bán hàng: `SO-2026-00001` SUBMITTED, `OC-M6: 0/20`, chỉ có nút Soạn hàng (chưa soạn thì chưa có nút Giao hàng)."):
        para(doc, x, style="List Bullet")
    para(doc, "4. Tài khoản demo. Mọi tài khoản dùng chung một mật khẩu, ghi trong file Mat-khau-dang-nhap-cua-hang-vat-lieu-xay-dung.pdf (giữ riêng cho nhóm, không in kèm tài liệu nộp):")
    table(doc, [
        ("Tên đăng nhập", "Mật khẩu", "Vai trò", "Dùng ở bước"),
        ("`thukho`", "xem file mật khẩu", "THU_KHO", "1–9"),
        ("`banhang`", "xem file mật khẩu", "BAN_HANG", "7, 8, 9"),
        ("`quanly`", "xem file mật khẩu", "QUAN_LY", "10"),
        ("`muahang`", "xem file mật khẩu", "MUA_HANG", "10"),
    ], (3.6, 3.6, 3.4, 5.9))
    para(doc, "5. Mẹo đỡ phải đăng xuất: bật `bash scripts/online_start.sh`, mở địa chỉ ngrok trên máy thứ hai (điện thoại, laptop bạn "
              "Huy) và đăng nhập `banhang` ở đó. Bước 7, 8, 9 khi đó không cần đổi tài khoản trên máy chiếu.")
    para(doc, "6. Mở sẵn hai cửa sổ: file slide và trình duyệt. Phóng to trình duyệt (Cmd và dấu +) cho cả lớp đọc được.")

    doc.add_paragraph("Phần B. Kịch bản demo", style="Heading 1")
    step(doc, 1, "Mã tự sinh và chặn mã trùng", "thukho", "slide 7, 8, 22", [
        ("Tab Vật tư. Ô \"Tra mã hoặc quét mã vạch\" gõ `2000000000015`, bấm Tra.", "`OC-M6 - Ốc vít M6 (demo). Tồn: KHO-01: 150 cái`"),
        ("Form thêm vật tư: để trống ô Mã. Tên `Xi măng PCB50`, Đơn vị `bao`, Nhóm `Xi măng`, Theo dõi lô = Có. Bấm Thêm vật tư.",
         "`Đã thêm vật tư, mã XM-0001`"),
        ("Gõ lại cùng món kiểu khác: Tên `xi mang  pcb50` (không dấu, hai khoảng trắng), Đơn vị `Bao`. Bấm Thêm vật tư.",
         "`Vật tư 'Xi măng PCB50' (bao) đã có mã XM-0001, không tạo mã thứ hai`"),
        ("Tên `Ốc vít M8`, Đơn vị `cái`, Mã vạch `2000000000016`. Bấm Thêm vật tư.", "`Mã vạch 2000000000016 sai chữ số kiểm tra (đọc hoặc gõ nhầm)`"),
        ("Tab Nhập / xuất, khung Nhập kho. Loại hàng = Hàng mới (hệ thống tự sinh mã). Tên `Keo dán gạch C1 bao 25 kg`, Đơn vị `bao`, "
         "Số lượng `20`, Vị trí kệ `D-01-01`. Bấm Nhập kho.",
         "`Đã tạo mã KEO-0001 cho Keo dán gạch C1 bao 25 kg. Nhập 20 bao KEO-0001 thành công, tồn mới: 20`"),
    ], "Người không phải nghĩ ra mã nữa. Máy đoán nhóm từ tên: xi măng ra XM, keo ra KEO, rồi lấy số kế tiếp của nhóm. Gõ lại "
       "cùng món kiểu khác dấu, khác hoa thường thì máy nhận ra, không cấp mã thứ hai. Đơn mua có dòng hàng mới cũng đi qua đúng bước này.")
    step(doc, 2, "Nhận đơn PO-2026-00001 có kiểm nghiệm", "thukho", "slide 9–11", [
        ("Tab Mua hàng. Dòng `PO-2026-00001`, bấm Kiểm nghiệm, nhận hàng.", "Khung \"Kiểm nghiệm và nhận hàng: PO-2026-00001\" có hai dòng: XM-PCB40 (nhãn lô) còn 50, CAT-VANG còn 10."),
        ("Bấm Lập biên bản và nhập kho ngay, chưa điền gì.", "`Vật tư 'XM-PCB40' theo dõi lô: phải nhập số lô và hạn dùng`"),
        ("Dòng XM-PCB40: Đạt `48`, Không đạt `2`. Bấm lại.", "`Có hàng không đạt thì phải ghi lý do`"),
        ("Dòng XM-PCB40: Lý do `Bao rách`, Số lô `L2612`, Hạn dùng 30/04/2027, Vị trí kệ `B-02-01`. Dòng CAT-VANG: kệ `C-01-02`. "
         "Người giao hàng: Tài xế NCC-01. Bấm Lập biên bản và nhập kho.",
         "Khung \"Chứng từ nhận hàng\": `Đã lập biên bản kiểm nghiệm và nhập kho phần hàng đạt.` Một dòng `KN-2026-00001`, `PN-2026-00001`, Đạt 58, Không đạt 2."),
        ("Bấm Biên bản 03-VT, rồi Phiếu nhập 01-VT.", "Hai trang in mở ở cửa sổ mới. Phiếu nhập: XM-PCB40 theo chứng từ 50, thực nhập 48, lô L2612, kệ B-02-01; cộng 8.060.000."),
    ], "Hàng thật được gắn vào mã XM-PCB40 kèm lô, hạn, kệ, nhà cung cấp và hai số chứng từ. Hai bao rách không vào kho, đơn vẫn "
       "ORDERED chờ giao bù.")
    step(doc, 3, "Tồn theo lô, hạn, kệ, nguồn hàng", "thukho", "slide 8", [
        ("Tab Kho & tồn kho, bảng tồn theo lô.",
         "XM-PCB40 hai dòng: lô `DK-2026` hạn 2027-01-31 kệ `A-01-01` 12 bao; lô `L2612` hạn 2027-04-30 kệ `B-02-01`, NCC `NCC-01`, ngày nhập <ngày>, 48 bao."),
    ], "Một nhóm hàng trên kệ được định danh bằng kho, mã, lô, kệ, kèm nhà cung cấp và ngày nhập. Khách mua có thể chỉ định nguồn này.")
    step(doc, 4, "Xuất 50 bao theo FEFO", "thukho", "slide 14", [
        ("Tab Nhập / xuất, khung Xuất kho. Kho `KHO-01`, Vật tư `XM-PCB40`, Số lượng `50`, Số chứng từ `CT-DEMO-01`, để trống Lô. Bấm Xuất kho.",
         "`Xuất 50 bao XM-PCB40 thành công, tồn mới: 10. Lấy từ: lô DK-2026 kệ A-01-01 nhập <ngày> (12), lô L2612 kệ B-02-01 NCC NCC-01 nhập <ngày> (38)`"),
    ], "Không chọn lô thì kho tự lấy lô hạn gần nhất trước: hết 12 bao DK-2026 hạn tháng 1 rồi mới sang L2612.")
    step(doc, 5, "Soạn đơn SO-2026-00001 có quét", "thukho", "slide 16", [
        ("Tab Bán hàng. Dòng `SO-2026-00001`, bấm Soạn hàng, rồi Lập phiếu soạn.",
         "`Đã lập phiếu soạn SH-2026-00001: 1 vị trí lấy hàng`. Bảng: kệ —, OC-M6, lô (không lô), cần lấy 20, đã quét 0."),
        ("Ô \"Mã vật tư hoặc mã vạch\" gõ `CAT-VANG`, Số lượng 1, bấm Quét.",
         "`KHÔNG ĐÚNG: Lấy nhầm hàng: CAT-VANG (Cát vàng (demo)) không có trong đơn SO-2026-00001`"),
        ("Gõ `2000000000015` (mã vạch của OC-M6), Số lượng `25`, bấm Quét.",
         "`KHÔNG ĐÚNG: Lấy dư: OC-M6 lô (không lô) chỉ còn phải lấy 20, vừa quét 25`"),
        ("Sửa Số lượng thành `20`, bấm Quét.", "`Đã soạn đủ hàng cho SO-2026-00001. Bấm Giao hàng.` Hiện nút Đủ hàng: Giao hàng."),
        ("Tùy chọn: bấm In phiếu soạn.", "Phiếu soạn SH-2026-00001, xếp theo kệ, cột Đã quét 20."),
    ], "Kho chọn sẵn lô theo hạn gần trước nhưng chưa trừ tồn. Người soạn phải quét từng món: hàng lạ, sai lô, lấy dư đều bị chặn "
       "và hệ thống chỉ luôn phải lấy gì ở kệ nào. Chưa quét đủ thì không có nút giao.")
    step(doc, 6, "Giao tự giao, 2 kiện", "thukho", "slide 17", [
        ("Bấm Đủ hàng: Giao hàng. Cách giao = Tự giao bằng xe của mình, Xe = `DEMO-TC01 · Xe tải cẩu`, Số kiện `2`. Bấm Xuất kho và giao.",
         "`Đã xuất kho đơn SO-2026-00001: phiếu giao hàng PX-2026-00001, hóa đơn HD-2026-00001, vận đơn TG202600001. Bấm Phiếu giao hàng hoặc Hóa đơn để in, vào Vận đơn để in nhãn kiện và quét lên xe.`"),
        ("Bấm Phiếu giao hàng.", "Phiếu 02-VT: theo phiếu soạn SH-2026-00001, Số kiện: 2; vận đơn TG202600001, lô kệ thực lấy."),
        ("Tùy chọn: bấm In đơn hàng ở cùng dòng.", "Đơn đặt hàng SO-2026-00001, trạng thái Đã xuất kho, có tạm tính bằng chữ và chỗ khách ký."),
    ], "Xuất kho đi đúng vị trí đã quét. Mỗi lần giao có phiếu xuất kiêm giao hàng, hóa đơn, mã nhận hàng 6 số và vận đơn kèm hai nhãn kiện.")
    step(doc, 7, "Nhãn kiện, quét lên xe, mã nhận hàng", "thukho, banhang", "slide 16, 17", [
        ("Dòng SO-2026-00001, bấm Vận đơn, rồi In nhãn kiện.", "Hai nhãn 1/2 và 2/2, mã QR `TG202600001-K1`, `TG202600001-K2`, người nhận Khách lẻ demo."),
        ("Bấm Phiếu giao cho xe.", "Phiếu giao hàng cho xe VD-2026-00001: xe DEMO-TC01, tài xế, người nhận, 2 kiện có ô tích, hàng không ghi giá, ô ký nhận và ô Không giao được. Không có mã nhận hàng."),
        ("Bấm Bắt đầu giao khi chưa quét kiện nào.", "`Còn 2 kiện chưa quét lên xe: TG202600001-K1, TG202600001-K2`"),
        ("Ô \"Quét nhãn kiện lên xe\" gõ `TG202600001-K1`, Enter; rồi `TG202600001-K2`, Enter.", "`Đã quét TG202600001-K1: 1/2 kiện`, rồi `Đã quét TG202600001-K2: 2/2 kiện`. Hai nhãn có dấu ✓."),
        ("Bấm Bắt đầu giao.", "Vận đơn `Đang giao`."),
        ("Đăng nhập `banhang` (hoặc máy thứ hai). Tab Bán hàng, dòng SO-2026-00001, bấm Mã nhận hàng.", "Hộp báo `Mã nhận hàng đơn SO-2026-00001: <mã>` kèm lời dặn báo riêng cho khách. Bấm Hóa đơn: có ô Mã nhận hàng."),
        ("Quay lại `thukho`. Vận đơn, bấm Đã giao. Hỏi tên: `Anh Hùng`. Hỏi mã: gõ sai, ví dụ `123456`.", "`Sai mã nhận hàng: không giao. Hỏi lại khách mã 6 số in trên hóa đơn hoặc tin nhắn`"),
        ("Bấm Đã giao lại, tên `Anh Hùng`, mã đúng.", "Vận đơn `Giao thành công`. Đơn hiện `Đã giao: Anh Hùng`."),
        ("Bấm Trang tra cứu cho khách.", "Ba mốc: Đã tạo vận đơn, Đang giao, Giao thành công. Người nhận `K. l. demo 090****011`, không có địa chỉ."),
    ], "Thiếu kiện thì xe không đi. Mã nhận hàng chỉ bán hàng thấy, thủ kho và tài xế không thấy; khách đọc đúng mã thì mới tính là đã giao. "
       "Khách tra cứu bằng mã vận đơn mà không lộ thông tin cá nhân.")
    step(doc, 8, "Hãng mô phỏng: kiện lạ, giao hỏng, hoàn kho", "banhang, thukho", "slide 16", [
        ("`banhang`: tab Bán hàng, Khách hàng `KH-02 - Công trình demo C`, Vật tư OC-M6, Số lượng 10, bấm + Thêm dòng, rồi Tạo đơn (nháp), rồi Gửi ở dòng đơn mới.", "`Đã tạo đơn SO-2026-00002`"),
        ("`thukho`: Soạn hàng, Lập phiếu soạn, quét `OC-M6` số lượng 10. Đủ hàng: Giao hàng, Cách giao = Gửi hãng vận chuyển (mô phỏng), "
         "Thu hộ = Có, Số kiện 1. Bấm Xuất kho và giao.", "Đơn SHIPPED, vận đơn `SIM<9 số>`. Tra `OC-M6`: tồn còn 120."),
        ("Bấm Vận đơn, rồi Mô phỏng: đã lấy hàng.", "`Còn 1 kiện chưa quét lên xe: SIM…-K1`"),
        ("Quét nhầm nhãn của đơn trước: `TG202600001-K1`.", "`KHÔNG XẾP: kiện TG202600001-K1 thuộc vận đơn TG202600001 (đơn SO-2026-00001), không phải SIM… (đơn SO-2026-00002)`"),
        ("Quét đúng nhãn `SIM…-K1` (mã hiện ngay trên khung vận đơn). Bấm Mô phỏng ba lần.", "Đã lấy hàng, Đang trung chuyển, Đang giao."),
        ("Bấm Mô phỏng: giao thất bại, rồi Mô phỏng: hoàn về kho.", "Vận đơn `Đã hoàn hàng về kho`. Đơn hiện `Đã hoàn kho HK-2026-00001`."),
        ("Tab Vật tư, tra `OC-M6`.", "`OC-M6 - Ốc vít M6 (demo). Tồn: KHO-01: 130 cái`"),
    ], "Kiện của đơn khác không lên được xe. Hãng báo hoàn hàng thì hệ thống tự nhập lại đúng lô, kệ đã xuất, có phiếu hoàn kho, "
       "và đơn này không tính doanh thu.")
    step(doc, 9, "Tùy chọn: Saga hoàn tác", "banhang, thukho", "slide 15", [
        ("`banhang`: Khách hàng `KH-01`, thêm dòng OC-M6 số lượng 10 và dòng CAT-VANG số lượng 5 (mỗi dòng bấm + Thêm dòng). Tạo đơn (nháp), rồi Gửi.", "`Đã tạo đơn SO-2026-00003`"),
        ("`thukho`: Soạn hàng, Lập phiếu soạn. Quét `OC-M6` 10, rồi `CAT-VANG` 5.", "`Đã lập phiếu soạn SH-2026-00003: 2 vị trí lấy hàng`, rồi `Đã soạn đủ hàng cho SO-2026-00003. Bấm Giao hàng.`"),
        ("Giả lập tổ khác lấy mất cát: tab Nhập / xuất, Xuất kho CAT-VANG số lượng `8`.", "Tồn mới của CAT-VANG còn 2."),
        ("Tab Bán hàng, SO-2026-00003, Giao hàng, Khách tự lấy, Xuất kho và giao.",
         "`Giao hàng thất bại, đã hoàn tác 1 lệnh xuất: Không đủ tồn kho: hiện có 2, yêu cầu 5; lô đã soạn không còn đủ, bấm Soạn lại`"),
        ("Tra `OC-M6`.", "`OC-M6 - Ốc vít M6 (demo). Tồn: KHO-01: 130 cái`: 10 cái đã xuất trước đó được nhập lại."),
    ], "Dòng ốc vít xuất trước, dòng cát lỗi vì lô đã soạn bị lấy mất. Sales nhập lại 10 cái ốc vít vào đúng lô cũ, đơn vẫn chờ giao. "
       "Hệ thống không tự lấy lô khác thay vào, vì như thế là giao sai thứ đã quét.")
    step(doc, 10, "Duyệt đơn và phân quyền", "quanly, muahang", "slide 12, 18", [
        ("Đăng nhập `quanly`. Tab Mua hàng, dòng `PO-2026-00002` (19.000.000 đ, vượt hạn mức), bấm Duyệt.", "Đơn chuyển ORDERED. Quản lý thấy thêm tab Phân tích."),
        ("Đăng nhập `muahang`, mở tab Nhập / xuất.", "Không có form nhập, xuất kho: giao diện ẩn theo vai trò."),
        ("Muốn chứng minh máy chủ chặn chứ không chỉ ẩn nút: chạy hai lệnh ở Phần C trong Terminal.", "`… không có quyền thực hiện thao tác này` [403] và `Chưa đăng nhập` [401]."),
    ], "Đơn trên 10 triệu phải có quản lý duyệt. Mua hàng không nhập kho được, kể cả khi gọi thẳng API hay gọi thẳng cổng dịch vụ.")
    step(doc, 11, "Danh bạ dịch vụ", "bất kỳ", "slide 20", [
        ("Tab Vai trò & tài khoản.", "Ma trận quyền ghi theo endpoint và danh bạ tám dịch vụ: lớp, trạng thái UP, phiên bản."),
        ("Bấm liên kết `/api/docs` hoặc Swagger của Catalog ở chân trang.", "Tài liệu OpenAPI do FastAPI tự sinh."),
    ], "Gateway công bố danh bạ tám dịch vụ; mỗi dịch vụ tự mô tả API của mình.")
    step(doc, 12, "Tùy chọn: giám sát bằng Prometheus", "không cần đăng nhập", "slide 24", [
        ("Trên máy chạy hệ thống, mở http://127.0.0.1:9090/targets.", "Tám khung gateway, auth, catalog, inventory, purchasing, reporting, sales, shipping, mỗi khung `1 / 1 up`."),
        ("Tùy chọn: trong Terminal chạy `kill $(cat run/reporting.pid)`, đợi khoảng 20 giây, tải lại trang.",
         "Khung reporting `0 / 1 up`, nhãn DOWN, dòng `connection refused`. Chạy `bash scripts/start_all.sh` để bật lại."),
    ], "Không cần ai báo dịch vụ chết: Prometheus kéo số liệu 15 giây một lần, dịch vụ nào không trả lời là báo DOWN.")

    doc.add_paragraph("Phần C. Lệnh dùng trong Terminal (bước 10, tùy chọn)", style="Heading 1")
    para(doc, "Mua hàng gọi nhập kho qua gateway, có token đúng nhưng sai vai trò (thay MAT_KHAU_MUAHANG bằng mật khẩu trong file mật khẩu):")
    code(doc, 'T=$(curl -s -X POST localhost:9100/api/auth/login -H "content-type: application/json" \\\n'
              '  -d \'{"username":"muahang","password":"MAT_KHAU_MUAHANG"}\' | python3 -c "import json,sys;print(json.load(sys.stdin)[\'access_token\'])")\n'
              'curl -s -w "  [%{http_code}]\\n" -X POST localhost:9100/api/inventory/movements/receive \\\n'
              '  -H "Authorization: Bearer $T" -H "content-type: application/json" -d \'{"warehouse_id":1,"item_id":1,"qty":1}\'')
    para(doc, "Gọi thẳng cổng inventory 9102, bỏ qua gateway, không token:")
    code(doc, 'curl -s -w "  [%{http_code}]\\n" -X POST localhost:9102/movements/receive \\\n'
              '  -H "content-type: application/json" -d \'{"warehouse_id":1,"item_id":1,"qty":1}\'')

    doc.add_paragraph("Phần D. Sau demo", style="Heading 1")
    para(doc, "Demo làm thay đổi dữ liệu: đơn PO-2026-00001 đã nhận, SO-2026-00001 đã giao. Muốn demo lại (tập dượt, hoặc thầy yêu cầu "
              "làm lại) thì chạy lại `bash scripts/reset_demo.sh`. Mỗi lần reset để lại một bản sao trong `data-backup/`, có thể xóa "
              "thư mục đó khi không cần nữa.")

    doc.add_paragraph("Phần E. Sự cố thường gặp", style="Heading 1")
    table(doc, [
        ("Hiện tượng", "Cách xử lý"),
        ("Trang http://127.0.0.1:9100 không mở", "Chạy `bash scripts/start_all.sh`, rồi `curl -s localhost:9100/api/health`; cả tám mục phải UP."),
        ("Thông báo \"Dịch vụ … không khả dụng\" (503)", "Một dịch vụ đã dừng. Xem `logs/<tên>.log`, chạy lại `bash scripts/start_all.sh` (chỉ khởi động dịch vụ còn thiếu)."),
        ("Không thấy nút Giao hàng ở đơn bán", "Đúng thiết kế: phải Soạn hàng và quét đủ trước. Nếu đã quét đủ mà vẫn không thấy thì tải lại trang."),
        ("Giao hàng báo \"lô đã soạn không còn đủ\"", "Lô vừa bị xuất cho việc khác. Mở Soạn hàng, bấm Soạn lại từ đầu rồi Lập lại phiếu soạn (theo tồn hiện tại), quét lại."),
        ("Bấm Đã giao không hiện hộp hỏi mã", "Trình duyệt đang chặn hộp thoại của trang. Cho phép hộp thoại cho 127.0.0.1, hoặc dùng Chrome thường thay vì cửa sổ ẩn danh."),
        ("\"Nhập sai mã nhận hàng quá 5 lần\"", "Đăng nhập `banhang`, dòng đơn đó bấm Mở khóa mã, rồi nhập lại."),
        ("Không thấy nút Kiểm nghiệm, nhận hàng", "Đang đăng nhập sai vai trò (cần `thukho`) hoặc đơn đã nhận rồi. Kiểm tra góc trên phải; nếu đơn đã nhận thì reset."),
        ("Bấm in chứng từ, in nhãn mà không thấy gì", "Trình duyệt chặn cửa sổ bật lên. Cho phép pop-up cho 127.0.0.1 rồi bấm lại."),
        ("Đăng nhập báo sai mật khẩu", "Mật khẩu có ký tự @ ở cuối; xem file mật khẩu. Mật khẩu lấy từ `.env` (`DEMO_PASSWORD_<VAI_TRO>`) lúc chạy reset_demo.sh."),
        ("Muốn máy khác (kế toán, bán hàng) vào cùng lúc", "Chạy `bash scripts/online_start.sh`, dòng cuối là địa chỉ ngrok để mở trên máy khác. Xong buổi thì `bash scripts/online_stop.sh`."),
        ("Cổng 9100 bị chiếm", "`lsof -i :9100` để xem tiến trình nào giữ cổng; `bash scripts/stop_all.sh` rồi chạy lại."),
        ("Máy ở lớp không chạy được", "Dùng slide 11, 17 (ảnh chứng từ thật), slide 16, 22, 24, 25 (kết quả chạy thật) thay cho demo, nói rõ là kết quả đã chạy trước."),
    ], (5.6, 10.9))
    para(doc, "Không dùng Docker cho buổi demo: cấu hình Docker Compose chưa được build và chạy thật. Hãng vận chuyển trong demo là "
              "mô phỏng; xe DEMO-… là dữ liệu mẫu.", italic=True, color=GREY)

    footer = doc.sections[0].footer.paragraphs[0]
    footer.text = "Hướng dẫn demo · Quản lý cửa hàng vật liệu xây dựng v2 · Môn 504070"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.runs[0].font.size = Pt(9)
    doc.save(OUT)
    print("OK", OUT)


main()
