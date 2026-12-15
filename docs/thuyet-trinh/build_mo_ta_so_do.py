"""Tài liệu mô tả các sơ đồ: mỗi hình có ảnh thu nhỏ, cách đọc, điểm chính và chỗ khớp với code.

Chạy:  python build_mo_ta_so_do.py <file .docx ra> <thư mục sơ đồ in (để lấy khổ giấy)>
"""
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from so_do import DIAGRAMS  # noqa: E402

PNG = HERE.parent / "diagrams" / "out"
OUT, PRINT_DIR = sys.argv[1], Path(sys.argv[2])
DARK, TEAL, GREY = RGBColor(0x1F, 0x3B, 0x36), RGBColor(0x2F, 0x7D, 0x6D), RGBColor(0x55, 0x5F, 0x5C)


def paper_of(name: str) -> str:
    hits = sorted(PRINT_DIR.glob(f"{name}_*.pdf"))
    return hits[0].stem.rsplit("_", 1)[1] if hits else "?"


def label(doc, head, body):
    p = doc.add_paragraph()
    r = p.add_run(head + " ")
    r.bold, r.font.color.rgb = True, DARK
    p.add_run(body)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def main():
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(2)
        s.left_margin, s.right_margin = Cm(2.5), Cm(2)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(13)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    st.paragraph_format.space_after = Pt(5)
    st.paragraph_format.line_spacing = 1.2
    for name, size in (("Title", 20), ("Heading 1", 15)):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.bold = "Times New Roman", Pt(size), True
        s.font.color.rgb = DARK
        rf = s.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(attr), None)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(attr), "Times New Roman")

    doc.add_paragraph("Mô tả các sơ đồ: Quản lý cửa hàng vật liệu xây dựng (phiên bản 2)", style="Title")
    intro = doc.add_paragraph()
    r = intro.add_run("Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002) · Môn 504070")
    r.italic, r.font.color.rgb = True, GREY
    doc.add_paragraph(
        "Tài liệu đi kèm bộ sơ đồ in. Mỗi hình có ảnh thu nhỏ để nhận ra, còn bản đọc rõ chữ là file PDF riêng cùng số hình "
        "trong thư mục sơ đồ để photo. Đuôi tên file ghi khổ giấy: hình nhiều chữ in A3, hình ít chữ in A4. Tất cả sơ đồ vẽ "
        "lại theo code phiên bản 2 ngày 02/12/2026 (Hình 1 tới 11 theo bản nhóm đã sửa, đã đối chiếu lại với code; Hình 13, 14 thêm mới, số liệu từ lần chạy thật), nguồn Mermaid nằm ở docs/diagrams/src trong file code.")
    t = doc.add_table(rows=1, cols=4)
    t.style = "Table Grid"
    for i, h in enumerate(("Hình", "Tên", "Khổ in", "Dùng ở")):
        t.rows[0].cells[i].text = h
        t.rows[0].cells[i].paragraphs[0].runs[0].bold = True
    for n, d in enumerate(DIAGRAMS, 1):
        cells = t.add_row().cells
        for i, v in enumerate((str(n), d[2], paper_of(d[1]), d[3])):
            cells[i].text = v
    for row in t.rows:
        for i, w in enumerate((1.4, 7.6, 1.8, 5.7)):
            row.cells[i].width = Cm(w)
    for i, w in enumerate((1.4, 7.6, 1.8, 5.7)):
        t.columns[i].width = Cm(w)

    for n, (src, name, title, slide, caption, how, points, code, notes) in enumerate(DIAGRAMS, 1):
        # sang trang bằng thuộc tính của tiêu đề, không chèn dấu ngắt: trang trước vừa đầy thì không sinh trang trắng
        doc.add_paragraph(f"Hình {n}. {title}", style="Heading 1").paragraph_format.page_break_before = True
        meta = doc.add_paragraph()
        r = meta.add_run(f"File in: {name}_{paper_of(name)}.pdf · {slide}")
        r.font.size, r.font.color.rgb = Pt(11), TEAL
        img = PNG / f"{src}.png"
        w, h = Image.open(img).size
        width_cm = min(16.0, 10.0 * w / h)
        pic = doc.add_paragraph()
        pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic.add_run().add_picture(str(img), width=Cm(width_cm))
        label(doc, "Nội dung.", caption)
        label(doc, "Cách đọc.", how)
        p = doc.add_paragraph()
        r = p.add_run("Điểm chính.")
        r.bold, r.font.color.rgb = True, DARK
        p.paragraph_format.keep_with_next = True
        for x in points:
            doc.add_paragraph(x, style="List Bullet")
        for x in notes:
            label(doc, "Ghi chú.", x)
        label(doc, "Khớp với code:", code)

    footer = doc.sections[0].footer.paragraphs[0]
    footer.text = "Mô tả sơ đồ · Quản lý cửa hàng vật liệu xây dựng v2 · Môn 504070"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.runs[0].font.size = Pt(9)
    doc.save(OUT)
    print("OK", OUT)


main()
