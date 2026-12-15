"""Dữ liệu mẫu để nhập kho khi demo: ba đơn mua khai báo hàng mới bằng tên (hệ thống tự sinh mã) và số liệu
kiểm nghiệm khi nhận hàng. Chạy thử trên bộ dịch vụ tạm để ghi lại mã sinh ra, tổng tiền, số chứng từ thật.

Chạy:
  python du_lieu_mau_nhap_kho.py api <API_BASE> <file kết quả .json>   chạy thử trên bộ dịch vụ VỪA SEED (không dùng demo)
  python du_lieu_mau_nhap_kho.py pdf <file kết quả .json> <file .pdf>    in PDF từ dữ liệu + kết quả đã chạy
"""
import json
import sys
from pathlib import Path

# Mỗi dòng: (tên hàng, ĐVT, nhóm, mã vạch, theo dõi lô, số lượng, đơn giá,
#            kiểm nghiệm: (đạt, không đạt, lý do, số lô, hạn dùng, kệ))
ORDERS = [
    {"key": "A", "supplier": "NCC-01", "note": "Đơn mẫu A: xi măng, vữa, keo, sơn (có lô, hạn dùng)", "lines": [
        ("Xi măng PCB30 bao 50 kg", "bao", "Xi măng", "2000000000039", True, 40, 88000, (38, 2, "Bao rách", "L2612B", "2027-03-31", "A-01-02")),
        ("Keo dán gạch bao 25 kg", "bao", "Xi măng, vữa", "2000000000053", True, 10, 120000, (10, 0, "", "K2611", "2027-05-31", "A-02-02")),
        ("Vữa khô trộn sẵn M75 bao 40 kg", "bao", "Xi măng, vữa", "", True, 20, 75000, (20, 0, "", "V2612", "2026-12-30", "A-02-01")),
        ("Sơn nước nội thất thùng 18 lít", "thùng", "Sơn", "2000000000060", True, 2, 1450000, (2, 0, "", "S2612", "2028-12-31", "D-01-01")),
    ]},
    {"key": "B", "supplier": "NCC-02", "note": "Đơn mẫu B: điện nước, trên 10 triệu nên chờ QUAN_LY duyệt", "lines": [
        ("Dây điện CV 1,5 mm²", "m", "Điện", "2000000000091", False, 500, 6500, (500, 0, "", "", "", "E-01-01")),
        ("Dây điện CV 4,0 mm²", "m", "Điện", "2000000000107", False, 300, 16500, (300, 0, "", "", "", "E-01-02")),
        ("Aptomat 1 pha 20 A", "cái", "Điện", "2000000000114", False, 20, 95000, (19, 1, "Vỡ vỏ", "", "", "E-02-01")),
        ("Ống nhựa PVC phi 21, cây 4 m", "cây", "Ống nước", "2000000000077", False, 100, 32000, (100, 0, "", "", "", "C-02-01")),
        ("Co PVC phi 27 góc 90°", "cái", "Ống nước", "2000000000084", False, 200, 4500, (200, 0, "", "", "", "C-02-02")),
        ("Ốc vít M10", "cái", "Ốc vít", "2000000000121", False, 1000, 1500, (1000, 0, "", "", "", "F-01-01")),
    ]},
    {"key": "C", "supplier": "NCC-01", "note": "Đơn mẫu C: thép, cát, đá (không theo dõi lô)", "lines": [
        ("Thép cây phi 12, cây 11,7 m", "cây", "Thép", "", False, 30, 185000, (30, 0, "", "", "", "B-01-01")),
        ("Cát bê tông", "m3", "Cát, đá", "", False, 5, 420000, (5, 0, "", "", "", "BAI-01")),
        ("Đá 1x2", "m3", "Cát, đá", "", False, 5, 380000, (5, 0, "", "", "", "BAI-02")),
    ]},
]


def run_api(base, out):
    import httpx
    tok = lambda u: {"Authorization": "Bearer " + httpx.post(f"{base}/auth/login", json={"username": u, "password": u + "123"}).json()["access_token"]}
    MH, QL, TK = tok("muahang"), tok("quanly"), tok("thukho")
    sups = {s["code"]: s["id"] for s in httpx.get(f"{base}/purchasing/suppliers", headers=MH).json()}
    wh = next(w["id"] for w in httpx.get(f"{base}/inventory/warehouses", headers=TK).json() if w["code"] == "KHO-01")
    result = []
    for o in ORDERS:
        lines = [{"new_item": {"name": n, "unit": u, "category": c, "barcode": b or None, "track_lot": lot}, "qty": q, "unit_price": p}
                 for n, u, c, b, lot, q, p, _k in o["lines"]]
        r = httpx.post(f"{base}/purchasing/orders", headers=MH, timeout=15,
                       json={"supplier_id": sups[o["supplier"]], "warehouse_id": wh, "note": o["note"], "lines": lines})
        assert r.status_code == 201, r.text
        order = r.json()
        st = httpx.post(f"{base}/purchasing/orders/{order['id']}/confirm", headers=MH).json()["status"]
        status_after_confirm = st
        if st == "PENDING_APPROVAL":
            st = httpx.post(f"{base}/purchasing/orders/{order['id']}/approve", headers=QL).json()["status"]
        recv = []
        for line, (n, u, c, b, lot, q, p, (ok, bad, why, ln, exp, bn)) in zip(order["lines"], o["lines"]):
            recv.append({"line_id": line["id"], "qty": ok, "qty_rejected": bad, "reject_reason": why,
                         "lot_no": ln, "expiry_date": exp or None, "bin": bn})
        rr = httpx.post(f"{base}/purchasing/orders/{order['id']}/receive", headers=TK, json={"delivered_by": "Tài xế " + o["supplier"], "lines": recv}, timeout=20)
        assert rr.status_code == 200, rr.text
        insp = httpx.get(f"{base}/purchasing/orders/{order['id']}/inspections", headers=TK).json()[-1]
        note = httpx.get(f"{base}/purchasing/receiving-notes/{insp['receipt_no']}", headers=TK).json()
        result.append({"key": o["key"], "code": order["code"], "total": order["total"], "status_after_confirm": status_after_confirm,
                       "status_final": rr.json()["status"], "codes": [n["code"] for n in order["new_items"]],
                       "kn": insp["code"], "pn": insp["receipt_no"], "pn_total": note["total"]})
        print(o["key"], order["code"], status_after_confirm, "→", rr.json()["status"], [n["code"] for n in order["new_items"]], insp["code"], insp["receipt_no"], note["total"])
    lots = httpx.get(f"{base}/inventory/stock/lots", headers=TK).json()
    result_lots = {l["lot_no"]: l["status"] for l in lots if l["lot_no"]}
    print(result_lots)
    Path(out).write_text(json.dumps({"orders": result, "lots": result_lots}, ensure_ascii=False, indent=1))


def pdf(res_file, out):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    res = json.loads(Path(res_file).read_text())
    F = Path("/System/Library/Fonts/Supplemental")
    for n, f in (("Arial", "Arial.ttf"), ("Arial-Bold", "Arial Bold.ttf"), ("Mono", "Courier New.ttf"), ("Mono-Bold", "Courier New Bold.ttf")):
        pdfmetrics.registerFont(TTFont(n, str(F / f)))
    DARK, GREY, AMBER = colors.HexColor("#1F3B36"), colors.HexColor("#555F5C"), colors.HexColor("#9A5B0F")
    st = lambda font="Arial", size=9.3, leading=11.6, **k: ParagraphStyle("x", fontName=font, fontSize=size, leading=leading, **k)
    H1, H2, BODY, SMALL = st("Arial-Bold", 16, 20, textColor=DARK), st("Arial-Bold", 12, 15, textColor=DARK, spaceBefore=6, spaceAfter=3), st(size=10, leading=13.5), st(size=8.5, leading=11, textColor=GREY)
    C, M, MB, HD = st(), st("Mono", 9.3, 11.6), st("Mono-Bold", 9.5, 11.6, textColor=DARK), st("Arial-Bold", 8.8, 10.8, textColor=colors.white)
    money = lambda v: f"{v:,.0f}".replace(",", ".")

    def table(rows, widths, total_row=False):
        t = Table(rows, colWidths=[w * cm for w in widths], repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), DARK), ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#A9CBBF")),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF3F1")]),
                 ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]
        if total_row:
            style.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FBF1E1")))
        t.setStyle(TableStyle(style))
        return t

    story = [Paragraph("Dữ liệu mẫu nhập kho · Quản lý cửa hàng vật liệu xây dựng v2", H1),
             Paragraph("Lê Minh Đăng (520K0108), Bùi Quang Huy (523V0002) · Môn 504070 · đã chạy thử trọn từ lập đơn tới nhập kho ngày 02/12/2026", SMALL),
             Spacer(1, 5),
             Paragraph("Cách nhập: không gõ mã. Ở tab <b>Mua hàng</b> (đăng nhập <b>muahang</b>), với mỗi dòng gõ vào hàng \"Hoặc hàng mới\": tên hàng, đơn vị, "
                       "nhóm, mã vạch (nếu có), theo dõi lô; số lượng và đơn giá gõ ở hàng trên; bấm <b>+ Thêm hàng mới</b>. Đủ dòng thì bấm "
                       "<b>Tạo đơn (nháp)</b>: hệ thống tự cấp mã và báo mã vừa cấp. Sau đó <b>Xác nhận</b>; đơn trên 10 triệu cần <b>quanly</b> bấm "
                       "<b>Duyệt</b>. Cuối cùng <b>thukho</b> bấm <b>Kiểm nghiệm, nhận hàng</b> và điền theo bảng kiểm nghiệm.", BODY),
             Paragraph("Cột \"Mã sẽ được cấp\" đúng khi nhập trên dữ liệu vừa reset (bash scripts/reset_demo.sh) và theo thứ tự đơn A, B, C. "
                       "Nếu trước đó đã tạo hàng cùng nhóm thì số thứ tự lùi lại; gõ trùng tên hàng đã có thì hệ thống dùng lại mã cũ.", SMALL)]
    by_key = {r["key"]: r for r in res["orders"]}
    for i, o in enumerate(ORDERS):
        r = by_key[o["key"]]
        block = [Paragraph(f"Đơn {o['key']} · nhà cung cấp {o['supplier']} · {o['note'].split(': ', 1)[1]}", H2)]
        rows = [[Paragraph(h, HD) for h in ("#", "Tên hàng (gõ đúng như dưới)", "ĐVT", "Nhóm", "Mã vạch", "Theo dõi lô", "Số lượng", "Đơn giá (đ)", "Thành tiền (đ)", "Mã sẽ được cấp")]]
        total = 0
        for n_, (name, unit, cat, bar, lot, q, p, _k) in enumerate(o["lines"], 1):
            total += q * p
            rows.append([Paragraph(str(n_), C), Paragraph(name, C), Paragraph(unit, C), Paragraph(cat, C), Paragraph(bar or "—", M),
                         Paragraph("Có" if lot else "Không", C), Paragraph(money(q), C), Paragraph(money(p), C), Paragraph(money(q * p), C),
                         Paragraph(r["codes"][n_ - 1], MB)])
        rows.append([Paragraph("", C), Paragraph("<b>Cộng</b>", C), "", "", "", "", "", "", Paragraph(f"<b>{money(total)}</b>", C),
                     Paragraph(r["code"], MB)])
        assert abs(total - r["total"]) < 1, (o["key"], total, r["total"])
        block += [table(rows, (0.6, 5.0, 1.1, 2.2, 3.0, 1.6, 1.7, 2.0, 2.4, 3.2), total_row=True)]
        flow = "Xác nhận: ORDERED ngay (dưới 10 triệu)" if r["status_after_confirm"] == "ORDERED" else "Xác nhận: chờ duyệt (trên 10 triệu), quanly bấm Duyệt thì ORDERED"
        block += [Spacer(1, 3), Paragraph(f"Số đơn khi chạy thử: <b>{r['code']}</b>. {flow}.", SMALL)]
        story.append(KeepTogether(block))

    story += [PageBreak(), Paragraph("Bảng kiểm nghiệm khi nhận hàng (thukho điền vào khung Kiểm nghiệm, nhận hàng)", H2),
              Paragraph("Ô \"Đạt\" mặc định bằng số còn phải nhận: chỉ sửa ở dòng có hàng không đạt. Hàng theo dõi lô bắt buộc có số lô và hạn dùng. "
                        "Kệ có thể bỏ trống, nhưng ghi đủ thì bảng tồn theo lô và lệnh xuất mới chỉ được chỗ lấy.", BODY), Spacer(1, 4)]
    rows = [[Paragraph(h, HD) for h in ("Đơn", "Hàng", "Đạt", "Không đạt", "Lý do", "Số lô", "Hạn dùng", "Vị trí kệ")]]
    for o in ORDERS:
        for name, unit, cat, bar, lot, q, p, (ok, bad, why, ln, exp, bn) in o["lines"]:
            rows.append([Paragraph(o["key"], C), Paragraph(name, C), Paragraph(money(ok), C), Paragraph(money(bad) if bad else "0", C),
                         Paragraph(why or "—", C), Paragraph(ln or "—", M), Paragraph(exp or "—", C), Paragraph(bn, M)])
    story += [table(rows, (1.0, 7.0, 1.6, 1.8, 2.6, 2.6, 2.6, 2.6))]

    story += [Spacer(1, 8), Paragraph("Kết quả khi chạy thử (để đối chiếu)", H2)]
    rows = [[Paragraph(h, HD) for h in ("Đơn", "Số đơn", "Tổng đơn (đ)", "Biên bản", "Phiếu nhập", "Tiền nhập kho (đ)", "Trạng thái sau khi nhận")]]
    for r in res["orders"]:
        rows.append([Paragraph(r["key"], C), Paragraph(r["code"], MB), Paragraph(money(r["total"]), C), Paragraph(r["kn"], M), Paragraph(r["pn"], M),
                     Paragraph(money(r["pn_total"]), C), Paragraph(r["status_final"] + (" (còn chờ giao bù hàng không đạt)" if r["status_final"] == "ORDERED" else ""), C)])
    story += [table(rows, (1.0, 3.2, 2.6, 3.2, 3.2, 3.0, 5.6)), Spacer(1, 6)]
    warn = [k for k, v in res["lots"].items() if v == "SAP_HET_HAN"]
    story += [Paragraph("Sau khi nhận, tab Kho &amp; tồn kho hiện tồn theo lô. " +
                        (f"Lô {', '.join(warn)} có hạn gần nên được đánh dấu sắp hết hạn, và lệnh xuất FEFO sẽ lấy lô này trước. " if warn else "") +
                        "Số biên bản, phiếu nhập trên máy của bạn có thể lệch nếu trước đó đã nhận hàng.", SMALL),
              Spacer(1, 4),
              Paragraph("Muốn làm lại từ đầu: bash scripts/reset_demo.sh (dữ liệu cũ được cất vào data-backup/, không xóa).", st(size=9.5, leading=12, textColor=AMBER))]
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=1.3 * cm, rightMargin=1.3 * cm, topMargin=1.2 * cm, bottomMargin=1.1 * cm,
                      title="Dữ liệu mẫu nhập kho").build(story)
    print("OK", out)


if __name__ == "__main__":
    if sys.argv[1] == "api":
        run_api(sys.argv[2], sys.argv[3])
    else:
        pdf(sys.argv[2], sys.argv[3])
