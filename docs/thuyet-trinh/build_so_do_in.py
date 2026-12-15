"""Dựng lại từng sơ đồ thành một PDF riêng để đi photo.

Lấy sơ đồ vector từ docs/diagrams/out/*.pdf (mermaid-cli và Chrome xuất), cắt sát lề trắng
rồi đặt lên một trang mới có tiêu đề thống nhất "Hình N" và chú thích lấy từ so_do.py.
Khổ giấy chọn theo cỡ chữ sau khi thu nhỏ: chữ vẫn đọc được trên A4 thì in A4, không thì in A3.

Chạy:  python build_so_do_in.py <thư mục ra>
"""
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject
from reportlab.lib.pagesizes import A3, A4, landscape, portrait
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
SRC = Path(__file__).resolve().parents[1] / "diagrams" / "out"
OUT = Path(sys.argv[1])
FONT_DIR = Path("/System/Library/Fonts/Supplemental")
pdfmetrics.registerFont(TTFont("Arial", str(FONT_DIR / "Arial.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Bold", str(FONT_DIR / "Arial Bold.ttf")))

from so_do import DIAGRAMS  # noqa: E402

MARGIN = 34          # lề giấy, pt (khoảng 12 mm)
HEADER = 58          # chiều cao khối tiêu đề
FOOTER = 22
HEADER_CUT = 0       # file nguồn do mermaid-cli xuất, không có tiêu đề riêng
FOOTER_CUT = 0
MIN_TEXT = 7.6       # chiều cao chữ nhỏ nhất chấp nhận sau khi thu, pt (khoảng cỡ 6,5)
FOOT_TEXT = "Quản lý cửa hàng vật liệu xây dựng v2 (SOA) · Môn 504070 · Lê Minh Đăng 520K0108, Bùi Quang Huy 523V0002"


def caption_of(pdf: Path) -> str:
    """Dòng chú thích thứ hai của tiêu đề cũ, giữ lại làm lời giải thích ngắn."""
    lines = [l.strip() for l in subprocess.run(
        ["pdftotext", "-l", "1", str(pdf), "-"], capture_output=True, text=True, check=True
    ).stdout.splitlines() if l.strip()]
    return lines[1]


def body_bbox(pdf: Path):
    """Khung chứa phần thân sơ đồ, đơn vị pt, gốc ở góc dưới trái như PDF."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "p"
        subprocess.run(["pdftoppm", "-r", "144", "-png", "-singlefile", str(pdf), str(png)], check=True)
        im = Image.open(str(png) + ".png").convert("L")
    k = 2  # 144 dpi = 2 px mỗi pt
    W, H = im.size
    ink = ImageChops.difference(im, Image.new("L", im.size, 255)).point(lambda v: 255 if v > 8 else 0)
    ink = ink.crop((0, HEADER_CUT * k, W, H - FOOTER_CUT * k))
    x0, y0, x1, y1 = ink.getbbox()
    y0 += HEADER_CUT * k
    y1 += HEADER_CUT * k
    pad = 4
    page_h = H / k
    return (x0 / k - pad, page_h - y1 / k - pad, x1 / k + pad, page_h - y0 / k + pad)


def median_text_height(pdf: Path) -> float:
    out = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    import re
    hs = sorted(float(b) - float(a) for a, b in re.findall(r'yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)"', out))
    hs = [h for h in hs if h > 0]
    return hs[len(hs) // 4]  # phân vị 25: đại diện cho chữ nhỏ trong sơ đồ


def fit(bw, bh, paper, note_h=0):
    best = None
    for size in (portrait(paper), landscape(paper)):
        aw = size[0] - 2 * MARGIN
        ah = size[1] - 2 * MARGIN - HEADER - FOOTER - note_h
        s = min(aw / bw, ah / bh)
        if best is None or s > best[0]:
            best = (s, size)
    return best


def header_footer(size, num, title, caption, slide, paper_name, notes=()):
    w, h = size
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=size)
    top = h - MARGIN
    c.setFillColorRGB(0.12, 0.23, 0.21)
    c.setFont("Arial-Bold", 15)
    c.drawString(MARGIN, top - 15, f"Hình {num}. {title}")
    c.setFont("Arial", 9.5)
    c.setFillColorRGB(0.42, 0.46, 0.45)
    c.drawRightString(w - MARGIN, top - 14, slide)
    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont("Arial", 10)
    c.drawString(MARGIN, top - 33, caption)
    c.setStrokeColorRGB(0.18, 0.49, 0.43)
    c.setLineWidth(0.8)
    c.line(MARGIN, top - 44, w - MARGIN, top - 44)
    # Ghi chú dưới hình: in sát trên chân trang, mỗi ý một dòng (tự xuống dòng nếu dài)
    c.setFont("Arial", 9)
    c.setFillColorRGB(0.2, 0.2, 0.2)
    lines = []
    for n in notes:
        lines += simpleSplit(n, "Arial", 9, w - 2 * MARGIN)
    for i, line in enumerate(reversed(lines)):
        c.drawString(MARGIN, MARGIN + 12 + i * 12, line)
    c.setFont("Arial", 8)
    c.setFillColorRGB(0.42, 0.46, 0.45)
    c.drawString(MARGIN, MARGIN - 4, FOOT_TEXT)
    c.drawRightString(w - MARGIN, MARGIN - 4, f"Hình {num}/{len(DIAGRAMS)} · in khổ {paper_name}")
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


def build_one(num, src, title, slide, caption, notes=(), force_a4=False):
    pdf = SRC / f"{src}.pdf"
    x0, y0, x1, y1 = body_bbox(pdf)
    bw, bh = x1 - x0, y1 - y0
    small = median_text_height(pdf)
    note_h = 14 * sum(1 + len(n) // 150 for n in notes) + (6 if notes else 0)
    s, size = fit(bw, bh, A4, note_h)
    paper = "A4"
    if small * s < MIN_TEXT and not force_a4:
        s, size = fit(bw, bh, A3, note_h)
        paper = "A3"
    w, h = size
    writer = PdfWriter()
    page = writer.add_page(header_footer(size, num, title, caption, slide, paper, notes))
    body = PdfReader(pdf).pages[0]
    for box in ("mediabox", "cropbox", "trimbox"):  # pypdf cắt phần ghép theo trimbox
        setattr(body, box, RectangleObject([x0, y0, x1, y1]))
    aw = w - 2 * MARGIN
    ah = h - 2 * MARGIN - HEADER - FOOTER - note_h
    dx = MARGIN + (aw - bw * s) / 2
    dy = h - MARGIN - HEADER - bh * s  # đặt sát dưới tiêu đề, phần trống dồn xuống cuối trang
    page.merge_transformed_page(body, Transformation().translate(-x0, -y0).scale(s).translate(dx, dy))
    writer.add_metadata({"/Title": f"Hình {num}. {title}"})
    return writer, paper, small * s


def build_set(out: Path, force_a4: bool):
    out.mkdir(parents=True, exist_ok=True)
    all_pages = PdfWriter()
    for num, (src, name, title, slide, caption, _how, _points, _code, notes) in enumerate(DIAGRAMS, 1):
        one, paper, text_h = build_one(num, src, title, slide, caption, notes, force_a4)
        path = out / f"{name}_{paper}.pdf"
        with open(path, "wb") as f:
            one.write(f)
        all_pages.append(str(path))
        print(f"{path.name:45s} {paper}  chữ nhỏ cao {text_h:.1f} pt")
    all_pages.add_metadata({"/Title": "Sơ đồ đồ án Quản lý cửa hàng vật liệu xây dựng v2"})
    with open(out / "Hinh-00-Tat-ca-so-do.pdf", "wb") as f:
        all_pages.write(f)


# Bộ chính: khổ giấy theo cỡ chữ (phần lớn là A3). Bộ phụ: ép hết về A4, chữ nhỏ hơn.
build_set(OUT, force_a4=False)
build_set(OUT / "Ban-A4-chu-nho-hon", force_a4=True)
