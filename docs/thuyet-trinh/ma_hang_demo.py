"""Danh sách mã hàng chuẩn để nhập tay khi demo, và PDF in ra từ danh sách đó.

Quy ước đặt mã: <NHÓM>-<QUY CÁCH>, chữ hoa không dấu, nối bằng dấu gạch ngang (theo common/codes.py).
Mã vạch dùng dải 20–29 của GS1 (mã nội bộ, không trùng hàng bán lẻ thật), chữ số cuối tính theo Mod 10.
Không trùng dữ liệu seed (XM-PCB40, THEP-D10, CAT-VANG, DAY-CV25, ONG-PVC27, OC-M6) và mã tạo ở bước 1
của hướng dẫn demo (XM-PCB50, OC-M8). Giá là giá tham chiếu cho demo, không phải giá thị trường.

Chạy:
  python ma_hang_demo.py check           kiểm tra quy tắc mã, mã vạch, trùng lặp (không cần dịch vụ)
  python ma_hang_demo.py api <API_BASE>  tạo thử từng mã qua API (dùng bộ dịch vụ tạm, không dùng demo)
  python ma_hang_demo.py pdf <file.pdf>  in danh sách ra PDF
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from common.codes import gtin_check_digit, normalize_code, normalize_gtin  # noqa: E402


def gtin(body12: str) -> str:
    return body12 + str(gtin_check_digit(body12))


# (mã, tên, đơn vị, nhóm, tồn tối thiểu, giá tham chiếu, mã vạch, theo dõi lô, (lô, hạn, kệ) mẫu khi nhập)
ITEMS = [
    ("XM-PCB30", "Xi măng PCB30 bao 50 kg", "bao", "Xi măng, vữa", 20, 88000, gtin("200000000003"), True, ("L2612B", "2027-03-31", "A-01-02")),
    ("XM-TRANG", "Xi măng trắng bao 40 kg", "bao", "Xi măng, vữa", 10, 160000, gtin("200000000004"), True, ("L2611W", "2027-01-15", "A-01-03")),
    ("VUA-M75", "Vữa khô trộn sẵn M75 bao 40 kg", "bao", "Xi măng, vữa", 10, 75000, "", True, ("V2612", "2026-12-30", "A-02-01")),
    ("KEO-GACH-25", "Keo dán gạch bao 25 kg", "bao", "Xi măng, vữa", 10, 120000, gtin("200000000005"), True, ("K2611", "2027-05-31", "A-02-02")),
    ("SON-NT-18L", "Sơn nước nội thất thùng 18 lít", "thùng", "Sơn", 5, 1450000, gtin("200000000006"), True, ("S2612", "2028-12-31", "D-01-01")),
    ("THEP-D12", "Thép cây phi 12, cây 11,7 m", "cây", "Thép", 50, 185000, "", False, ("", "", "B-01-01")),
    ("THEP-D16", "Thép cây phi 16, cây 11,7 m", "cây", "Thép", 30, 330000, "", False, ("", "", "B-01-02")),
    ("THEP-BUOC", "Dây thép buộc 1 ly", "kg", "Thép", 20, 24000, "", False, ("", "", "B-03-01")),
    ("CAT-BT", "Cát bê tông", "m3", "Cát, đá, gạch", 5, 420000, "", False, ("", "", "BAI-01")),
    ("DA-1X2", "Đá 1x2", "m3", "Cát, đá, gạch", 5, 380000, "", False, ("", "", "BAI-02")),
    ("GACH-ONG-8X18", "Gạch ống 8x8x18", "viên", "Cát, đá, gạch", 1000, 1300, "", False, ("", "", "BAI-03")),
    ("ONG-PVC21", "Ống nhựa PVC phi 21, cây 4 m", "cây", "Ống nước", 20, 32000, gtin("200000000007"), False, ("", "", "C-02-01")),
    ("CO-PVC27-90", "Co PVC phi 27 góc 90°", "cái", "Ống nước", 50, 4500, gtin("200000000008"), False, ("", "", "C-02-02")),
    ("DAY-CV15", "Dây điện CV 1,5 mm²", "m", "Điện", 200, 6500, gtin("200000000009"), False, ("", "", "E-01-01")),
    ("DAY-CV40", "Dây điện CV 4,0 mm²", "m", "Điện", 100, 16500, gtin("200000000010"), False, ("", "", "E-01-02")),
    ("CB-1P-20A", "Aptomat 1 pha 20 A", "cái", "Điện", 10, 95000, gtin("200000000011"), False, ("", "", "E-02-01")),
    ("OC-M10", "Ốc vít M10", "cái", "Ốc vít", 200, 1500, gtin("200000000012"), False, ("", "", "F-01-01")),
]

# Mã sai để thử: (gõ vào ô, ô nào, vì sao sai, thông báo hệ thống trả)
BAD = [
    ("Xi măng 30", "Mã", "có dấu và khoảng trắng", "422 · Mã 'Xi măng 30' không hợp lệ: chỉ gồm chữ không dấu, số và các ký tự - _ . ; …"),
    ("-THEP-D12", "Mã", "bắt đầu bằng dấu gạch ngang", "422 · Mã '-THEP-D12' không hợp lệ: …"),
    ("2000000000038", "Mã vạch", "sai chữ số cuối (đúng là …039)", "422 · Mã vạch 2000000000038 sai chữ số kiểm tra (đọc hoặc gõ nhầm)"),
    ("12345", "Mã vạch", "không đủ độ dài GTIN", "422 · Mã vạch phải là GTIN gồm 8, 12, 13 hoặc 14 chữ số"),
    ("XM-PCB40", "Mã", "trùng mã đã có", "409 · Mã vật tư 'XM-PCB40' đã tồn tại (kể cả vật tư đã ngừng dùng, …)"),
    ("2000000000015", "Mã vạch", "đã gắn với OC-M6", "409 · Mã vạch 2000000000015 đã gắn với vật tư 'OC-M6'"),
]

SEED_CODES = {"XM-PCB40", "THEP-D10", "CAT-VANG", "DAY-CV25", "ONG-PVC27", "OC-M6", "XM-PCB50", "OC-M8"}
SEED_BARCODES = {"2000000000015", "2000000000022", "2000000000016"}


def check():
    codes, bars = set(), set()
    for code, *_rest in ITEMS:
        assert normalize_code(code) == code, code
        assert code not in SEED_CODES and code not in codes, f"trùng mã {code}"
        codes.add(code)
        bar = _rest[5]
        if bar:
            assert normalize_gtin(bar) == bar, bar
            assert bar not in SEED_BARCODES and bar not in bars, f"trùng mã vạch {bar}"
            bars.add(bar)
        lot, exp, _bin = _rest[7]
        assert bool(lot) == _rest[6], f"{code}: lô mẫu phải có đúng khi theo dõi lô"
        if _bin:
            normalize_code(_bin)
    print(f"OK {len(ITEMS)} mã, {len(bars)} mã vạch, đúng quy tắc, không trùng")


def via_api(base):
    import httpx
    tok = httpx.post(f"{base}/auth/login", json={"username": "thukho", "password": "thukho123"}).json()["access_token"]
    h = {"Authorization": "Bearer " + tok}
    for code, name, unit, cat, mn, price, bar, lot, _sample in ITEMS:
        r = httpx.post(f"{base}/catalog/items", headers=h, json={"code": code, "name": name, "unit": unit, "category": cat,
                       "min_stock": mn, "unit_price": price, "barcode": bar or None, "track_lot": lot})
        print(r.status_code, code)
    for code, *_r in ITEMS:
        bar = _r[5]
        if bar:
            r = httpx.get(f"{base}/catalog/items/lookup/{bar}", headers=h)
            print(r.status_code, "tra", bar, "→", r.json().get("code"))
    wrong = [("Xi măng 30", None), ("-THEP-D12", None), ("OC-M11", "2000000000038"), ("OC-M12", "12345"),
             ("XM-PCB40", None), ("OC-M13", "2000000000015")]
    for code, bar in wrong:
        r = httpx.post(f"{base}/catalog/items", headers=h, json={"code": code, "name": "x", "unit": "cái", "barcode": bar})
        d = r.json().get("detail")
        print(r.status_code, code, bar, "→", d if isinstance(d, str) else d[0]["msg"])


def pdf(out):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    F = Path("/System/Library/Fonts/Supplemental")
    for n, f in (("Arial", "Arial.ttf"), ("Arial-Bold", "Arial Bold.ttf"), ("Mono", "Courier New.ttf"), ("Mono-Bold", "Courier New Bold.ttf")):
        pdfmetrics.registerFont(TTFont(n, str(F / f)))
    DARK, GREY, TEAL = colors.HexColor("#1F3B36"), colors.HexColor("#555F5C"), colors.HexColor("#2F7D6D")

    def st(font="Arial", size=9.5, leading=12, **k):
        return ParagraphStyle("x", fontName=font, fontSize=size, leading=leading, **k)

    H1, H2, BODY, SMALL = st("Arial-Bold", 16, 20, textColor=DARK), st("Arial-Bold", 12, 16, textColor=DARK, spaceBefore=8), st(size=10, leading=13.5), st(size=8.5, leading=11, textColor=GREY)
    C, CB, M, HD = st(), st("Arial-Bold"), st("Mono-Bold", 10, 12, textColor=DARK), st("Arial-Bold", 9, 11, textColor=colors.white)

    def table(rows, widths):
        t = Table(rows, colWidths=[w * cm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), DARK), ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#A9CBBF")),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF3F1")]),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    money = lambda v: f"{v:,.0f}".replace(",", ".")
    story = [
        Paragraph("Mã hàng chuẩn để nhập khi demo · Quản lý cửa hàng vật liệu xây dựng v2", H1),
        Paragraph("Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002) · Môn 504070 · 17 vật tư, đã tạo thử từng mã qua API ngày 02/12/2026", SMALL),
        Spacer(1, 6),
        Paragraph("Nhập ở tab <b>Vật tư</b>, đăng nhập <b>thukho</b>. Mã đặt theo dạng <font name='Mono-Bold'>NHÓM-QUY CÁCH</font>: chữ hoa không dấu, "
                  "số, dấu gạch ngang. Gõ chữ thường cũng được, hệ thống tự đổi sang chữ hoa. Mã không đổi được sau khi tạo, nên gõ kỹ trước khi bấm "
                  "Thêm vật tư. Mã vạch dùng dải 20–29 dành cho mã nội bộ, chữ số cuối đã tính đúng theo Mod 10. Giá là giá tham chiếu cho demo.", BODY),
        Spacer(1, 6),
    ]
    rows = [[Paragraph(h, HD) for h in ("Mã vật tư", "Tên vật tư", "ĐVT", "Nhóm", "Tồn tối thiểu", "Giá tham chiếu (đ)", "Mã vạch", "Theo dõi lô")]]
    for code, name, unit, cat, mn, price, bar, lot, _s in ITEMS:
        rows.append([Paragraph(code, M), Paragraph(name, C), Paragraph(unit, C), Paragraph(cat, C), Paragraph(money(mn), C),
                     Paragraph(money(price), C), Paragraph(bar or "—", st("Mono", 9.5, 12)), Paragraph("Có" if lot else "Không", CB if lot else C)])
    story += [table(rows, (3.6, 5.6, 1.3, 2.6, 2.0, 2.6, 3.4, 1.9))]

    story += [Paragraph("Lô, hạn dùng, vị trí kệ mẫu khi nhập kho", H2),
              Paragraph("Vật tư theo dõi lô bắt buộc có số lô và hạn dùng khi nhập (thiếu là bị chặn 422). Vật tư khác chỉ cần vị trí kệ, có thể bỏ trống. "
                        "Lô mẫu dưới đây còn hạn so với ngày 02/12/2026; VUA-M75 cố ý có hạn gần (30/12/2026) để thấy FEFO lấy lô này trước và "
                        "bảng tồn theo lô báo sắp hết hạn.", BODY), Spacer(1, 4)]
    rows = [[Paragraph(h, HD) for h in ("Mã vật tư", "Số lô", "Hạn dùng", "Vị trí kệ", "Ghi chú")]]
    for code, name, unit, cat, mn, price, bar, lot, (ln, exp, b) in ITEMS:
        rows.append([Paragraph(code, M), Paragraph(ln or "—", st("Mono", 9.5, 12)), Paragraph(exp or "—", C), Paragraph(b, st("Mono", 9.5, 12)),
                     Paragraph("bắt buộc lô và hạn" if lot else "không theo dõi lô", C)])
    story += [table(rows, (3.6, 3.0, 3.0, 3.0, 5.0))]

    story += [Paragraph("Mã sai để thử, kèm thông báo sẽ thấy", H2)]
    rows = [[Paragraph(h, HD) for h in ("Gõ vào", "Ô", "Vì sao sai", "Hệ thống trả")]]
    for v, field, why, res in BAD:
        rows.append([Paragraph(v, M), Paragraph(field, C), Paragraph(why, C), Paragraph(res, C)])
    story += [table(rows, (3.8, 2.0, 4.6, 12.6)),
              Spacer(1, 6),
              Paragraph("Tạo xong có thể tra lại ở ô \"Tra mã hoặc quét mã vạch\": gõ mã (chữ thường cũng được) hoặc mã vạch, ví dụ 2000000000039 ra XM-PCB30. "
                        "Muốn xóa sạch các mã đã nhập thì chạy bash scripts/reset_demo.sh.", SMALL)]
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=1.4 * cm, rightMargin=1.4 * cm, topMargin=1.3 * cm, bottomMargin=1.2 * cm,
                      title="Mã hàng chuẩn để nhập khi demo").build(story)
    print("OK", out)


if __name__ == "__main__":
    {"check": lambda: check(), "api": lambda: via_api(sys.argv[2]), "pdf": lambda: pdf(sys.argv[2])}[sys.argv[1]]()
