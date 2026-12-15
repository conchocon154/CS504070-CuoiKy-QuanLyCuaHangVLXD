"""Sinh bộ sơ đồ use case của phiên bản 2 (SVG, chỉ dùng thư viện chuẩn).

    python3 docs/diagrams/gen_use_cases.py

Bộ sơ đồ theo chuẩn UML:
  00-tac-nhan.svg      cây tổng quát hóa tác nhân (ADMIN là vai trò tổng)
  01-tong-quan.svg     tác nhân và các phân hệ (package), mỗi phân hệ ứng với một nhóm dịch vụ
  02..07-*.svg         use case chi tiết của từng phân hệ, có «include» và «extend»
                       (07-van-chuyen.svg thêm ở bản 2.5: xe, vận đơn, nhãn kiện, mã nhận hàng, hoàn kho)

ADMIN chỉ xuất hiện ở sơ đồ tác nhân, sơ đồ tổng quan và phân hệ Tài khoản. Ở các phân hệ
nghiệp vụ, ADMIN không được vẽ lặp vì đã kế thừa mọi vai trò nghiệp vụ.
"""

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent
INK, LINK, MUTED = "#1f2937", "#4b5563", "#6b7280"
FONT = "-apple-system, Segoe UI, Helvetica, Arial, sans-serif"

DEFS = (
    '<defs>'
    '<marker id="tri" markerUnits="userSpaceOnUse" markerWidth="14" markerHeight="14" refX="14" refY="7" orient="auto">'
    '<path d="M0,0 L14,7 L0,14 Z" fill="#fff" stroke="#1f2937" stroke-width="1.4"/></marker>'
    '<marker id="open" markerUnits="userSpaceOnUse" markerWidth="12" markerHeight="12" refX="11" refY="6" orient="auto">'
    '<path d="M0,0 L11,6 L0,12" fill="none" stroke="#1f2937" stroke-width="1.4"/></marker>'
    '</defs>'
)


class Svg:
    def __init__(self, w: float, h: float, title: str):
        w, h = int(round(w)), int(round(h))
        self.w, self.h = w, h
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">',
            DEFS,
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
            f'<text x="20" y="30" font-size="16" font-weight="700" fill="#111827">{escape(title)}</text>',
        ]

    def add(self, s: str) -> None:
        self.parts.append(s)

    def text(self, x, y, t, size=12, weight=400, fill="#111827", anchor="start", italic=False):
        style = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
                 f'text-anchor="{anchor}"{style}>{escape(t)}</text>')

    def line(self, x1, y1, x2, y2, color=LINK, width=1.2, dash=False, marker=None):
        d = ' stroke-dasharray="6 4"' if dash else ""
        m = f' marker-end="url(#{marker})"' if marker else ""
        self.add(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{color}" stroke-width="{width}"{d}{m}/>')

    def poly(self, pts, marker=None, width=1.6, dash=False):
        m = f' marker-end="url(#{marker})"' if marker else ""
        d = ' stroke-dasharray="6 4"' if dash else ""
        p = " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)
        self.add(f'<polyline points="{p}" fill="none" stroke="{INK}" stroke-width="{width}"{d}{m}/>')

    def actor(self, cx, hy, name, code="", abstract=False):
        self.add(f'<circle cx="{cx}" cy="{hy}" r="12" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        for x1, y1, x2, y2 in ((cx, hy + 12, cx, hy + 56), (cx - 24, hy + 34, cx + 24, hy + 34),
                               (cx, hy + 56, cx - 16, hy + 84), (cx, hy + 56, cx + 16, hy + 84)):
            self.line(x1, y1, x2, y2, color=INK, width=2)
        self.text(cx, hy + 104, name, 13, 700, anchor="middle", italic=abstract)
        if code:
            self.text(cx, hy + 120, code, 12, anchor="middle", fill="#374151")

    def ellipse(self, cx, cy, rx, ry, uc_id, name, faded=False):
        fill, stroke = ("#f3f4f6", "#9ca3af") if faded else ("#eff6ff", "#2563eb")
        self.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        self.add(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="12" fill="#111827">'
                 f'<tspan font-weight="700" fill="#1e40af">{uc_id}</tspan>  {escape(name)}</text>')

    def box(self, x, y, w, h, title, dash=False):
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{"#ffffff" if dash else "#f9fafb"}" '
                 f'stroke="#374151" stroke-width="1.4"{d}/>')
        self.text(x + 12, y + 20, title, 12.5, 700, fill="#374151")

    def save(self, name: str) -> None:
        (OUT / name).write_text("\n".join(self.parts + ["</svg>"]) + "\n", encoding="utf-8")
        print("đã ghi", name)


# ---------------------------------------------------------------------------
# Sơ đồ chi tiết một phân hệ: tác nhân trái/phải, use case một cột, «include»/«extend»
# ---------------------------------------------------------------------------

def subsystem(file, title, boundary, actors, ucs, relations=(), external=None, notes=()):
    """actors: [(key, tên, mã, phía 'L'|'R', abstract)]; ucs: [(id, tên, [actor keys])]
    relations: [("include"|"extend", từ_uc, tới_uc, điều kiện)]; external: (tiêu đề, [(id, tên)])"""
    rx, ry, dy = 165, 21, 62
    cx = 520
    has_right = any(a[3] == "R" for a in actors)
    ext_cx = 1060
    width = 1340 if external else (1040 if has_right else 1000)
    top = 70
    ys = {u[0]: top + 50 + i * dy for i, u in enumerate(ucs)}
    bottom = top + 50 + (len(ucs) - 1) * dy + 40

    # Vị trí tác nhân: trung bình vị trí các use case liên kết, giãn cách tối thiểu 170
    def place(side):
        group = [a for a in actors if a[3] == side]
        want = []
        for a in group:
            linked = [ys[u[0]] for u in ucs if a[0] in u[2]]
            want.append((sum(linked) / len(linked) if linked else top + 100, a))
        want.sort(key=lambda t: t[0])
        placed, last = [], -1e9
        for y, a in want:
            y = max(y - 40, last + 160, top + 10)
            placed.append((a, y))
            last = y
        return placed

    pos = {}
    for side, x in (("L", 140), ("R", width - 140 if not external else 0)):
        if side == "R" and not has_right:
            continue
        for a, hy in place(side):
            pos[a[0]] = (x, hy, side)
    # Khung và ghi chú nằm dưới cả use case lẫn tác nhân thấp nhất
    bottom = max(bottom, max(hy for _, hy, _ in pos.values()) + 135)
    height = bottom + 50 + 18 * len(notes)
    svg = Svg(width, height, title)

    # Khung phân hệ
    ext_ids = {e[0] for e in external[1]} if external else set()
    has_arcs = any(r[2] not in ext_ids for r in relations)
    svg.box(cx - rx - 40, top, 2 * rx + 80 + (155 if has_arcs else 0), bottom - top, boundary)
    if external:
        ext_title, ext_ucs = external
        svg.box(ext_cx - 155, top, 310, bottom - top, ext_title, dash=True)

    # Liên kết tác nhân - use case
    for uc_id, _, linked in ucs:
        for key in linked:
            x, hy, side = pos[key]
            if side == "L":
                svg.line(x + 24, hy + 34, cx - rx, ys[uc_id])
            else:
                svg.line(x - 24, hy + 34, cx + rx, ys[uc_id])

    # Use case ngoài phân hệ (được include)
    ext_y = {}
    if external:
        for ext_id, ext_name in external[1]:
            sources = [ys[r[1]] for r in relations if r[2] == ext_id]
            ext_y[ext_id] = sum(sources) / len(sources)
            svg.ellipse(ext_cx, ext_y[ext_id], 140, ry, ext_id, ext_name, faded=True)

    # «include» và «extend»
    arc_i = 0
    for kind, src, dst, cond in relations:
        label = f"«{kind}»"
        if dst in ext_y:
            x1, y1, x2, y2 = cx + rx, ys[src], ext_cx - 140, ext_y[dst]
            svg.line(x1, y1, x2, y2, color=INK, width=1.3, dash=True, marker="open")
            # Nhãn sát đầu mũi tên, căn phải, để không đè nhãn «extend» của các cung bên trong
            lx = x2 - 47
            ly = y1 + (y2 - y1) * (lx - 45 - x1) / (x2 - x1)
            above = y2 >= y1
            svg.text(lx, ly - 6 if above else ly + 16, label, 11, anchor="end", fill="#374151")
            if cond:
                svg.text(lx, ly + 13 if above else ly + 31, cond, 10.5, anchor="end", fill=MUTED)
            continue
        y1, y2 = ys[src], ys[dst]
        off = 55 + 30 * arc_i
        arc_i += 1
        x0 = cx + rx * 0.55
        sy1 = y1 + (ry - 2) * (1 if y2 > y1 else -1) * 0.85
        sy2 = y2 + (ry - 2) * (1 if y1 > y2 else -1) * 0.85
        svg.add(f'<path d="M {x0:.0f},{sy1:.0f} C {cx + rx + off:.0f},{sy1:.0f} {cx + rx + off:.0f},{sy2:.0f} {x0 + 18:.0f},{sy2:.0f}" '
                f'fill="none" stroke="{INK}" stroke-width="1.3" stroke-dasharray="6 4" marker-end="url(#open)"/>')
        lx, ly = cx + rx + off * 0.75 + 6, (y1 + y2) / 2
        svg.text(lx, ly, label, 11, fill="#374151")
        if cond:
            svg.text(lx, ly + 14, cond, 10.5, fill=MUTED)

    for uc_id, name, _ in ucs:
        svg.ellipse(cx, ys[uc_id], rx, ry, uc_id, name)

    for key, (x, hy, side) in pos.items():
        a = next(a for a in actors if a[0] == key)
        svg.actor(x, hy, a[1], a[2], abstract=a[4])

    for i, n in enumerate(notes):
        svg.text(20, bottom + 40 + 18 * i, n, 12, fill="#374151")
    svg.save(file)


# ---------------------------------------------------------------------------
# 00. Cây tác nhân
# ---------------------------------------------------------------------------

def actor_hierarchy():
    svg = Svg(1220, 726, "Sơ đồ tác nhân - tổng quát hóa (phiên bản 2)")
    parent = (500, 70)
    roles = [("Quản lý", "(QUAN_LY)"), ("Thủ kho", "(THU_KHO)"), ("Mua hàng", "(MUA_HANG)"),
             ("Bán hàng", "(BAN_HANG)"), ("Kế toán", "(KE_TOAN)")]
    xs = [140, 320, 500, 680, 860]
    row_y = 270
    admin = (500, 470)
    # 5 vai trò -> Người dùng nội bộ: kiểu chung một tam giác
    bus_y = 225
    for x in xs:
        svg.line(x, row_y - 14, x, bus_y, color=INK, width=1.6)
    svg.line(xs[0], bus_y, xs[-1], bus_y, color=INK, width=1.6)
    svg.poly([(parent[0], bus_y), (parent[0], parent[1] + 126)], marker="tri")
    # ADMIN -> từng vai trò: ADMIN kế thừa mọi vai trò nghiệp vụ
    bus2 = 425
    svg.line(admin[0], admin[1] - 14, admin[0], bus2, color=INK, width=1.6)
    svg.line(xs[0], bus2, xs[-1], bus2, color=INK, width=1.6)
    for x in xs:
        svg.poly([(x, bus2), (x, row_y + 134)], marker="tri")
    svg.actor(*parent, "Người dùng nội bộ", "(trừu tượng)", abstract=True)
    for (name, code), x in zip(roles, xs):
        svg.actor(x, row_y, name, code)
    svg.actor(*admin, "Quản trị viên", "(ADMIN)")
    # Tác nhân bên ngoài: không kế thừa Người dùng nội bộ, không có tài khoản
    svg.box(975, 200, 225, 260, "Bên ngoài hệ thống", dash=True)
    svg.actor(1087, 250, "Người nhận hàng", "(không đăng nhập)")
    notes = [
        "Người dùng nội bộ là tác nhân trừu tượng: mọi vai trò kế thừa UC-A1 Đăng nhập và UC-A2 Xem quyền.",
        "ADMIN là vai trò tổng: kế thừa use case của cả năm vai trò nghiệp vụ, thêm UC-A3 Tạo tài khoản.",
        "Vì vậy ADMIN không được vẽ lại trong sơ đồ các phân hệ nghiệp vụ.",
        "Người nhận hàng không có tài khoản: chỉ tra cứu vận đơn công khai (UC-V9) và đọc mã nhận hàng 6 số cho người giao.",
    ]
    for i, n in enumerate(notes):
        svg.text(20, 648 + 18 * i, n, 12, fill="#374151")
    svg.save("00-tac-nhan.svg")


# ---------------------------------------------------------------------------
# 01. Tổng quan: tác nhân - phân hệ
# ---------------------------------------------------------------------------

def overview():
    packages = [
        ("K", "Danh mục và kho", "catalog-service, inventory-service", ["UC-K1..K6: vật tư, kho, nhập/xuất, tồn kho"]),
        ("M", "Mua hàng", "purchasing-service", ["UC-M1..M6: NCC, lập, xác nhận, duyệt, nhận hàng, hủy"]),
        ("B", "Bán hàng", "sales-service", ["UC-B1..B12: khách hàng, lập, gửi, hủy, soạn hàng có quét,",
                                             "giao hàng, hoàn tác, mã nhận hàng, hoàn kho, in chứng từ"]),
        ("V", "Vận chuyển", "shipping-service", ["UC-V1..V9: xe, vận đơn, nhãn kiện, quét kiện lên xe,",
                                                  "hành trình giao, hoàn về kho, tra cứu công khai"]),
        ("R", "Báo cáo và phân tích", "reporting-service", ["UC-R1..R4: tổng quan, bán hàng, tồn kho, NCC"]),
        ("A", "Tài khoản và bảo mật", "auth-service, API gateway", ["UC-A1..A3: đăng nhập, xem quyền, tạo tài khoản"]),
    ]
    px, pw, ph, gap, py0 = 520, 440, 96, 50, 80
    box_h = len(packages) * (ph + gap) + 10
    notes = [
        "Mọi vai trò dùng phân hệ Tài khoản để đăng nhập (qua tác nhân trừu tượng Người dùng nội bộ, xem Hình 2).",
        "ADMIN kế thừa mọi vai trò nghiệp vụ nên chỉ vẽ liên kết riêng của ADMIN.",
        "Đường nối tác nhân – phân hệ nghĩa là tác nhân dùng một số use case trong phân hệ đó; chi tiết từng use case xem sơ đồ phân hệ (Hình 12, 18, 19).",
        "Người nhận hàng ở ngoài hệ thống, không đăng nhập: chỉ tra cứu vận đơn công khai, tên và số điện thoại đã che bớt.",
    ]
    notes_y = py0 - 30 + box_h + 44
    svg = Svg(1180, notes_y + 18 * len(notes) + 16, "Sơ đồ use case tổng quan - tác nhân và phân hệ")
    pkg_y = {}
    svg.box(px - 30, py0 - 30, pw + 60, box_h, "Hệ thống Quản lý cửa hàng vật liệu xây dựng v2")
    for i, (key, name, svc, lines) in enumerate(packages):
        y = py0 + 10 + i * (ph + gap)
        pkg_y[key] = y
        # Biểu tượng package: tab nhỏ phía trên
        svg.add(f'<rect x="{px}" y="{y - 12}" width="120" height="14" fill="#e0e7ff" stroke="#4338ca" stroke-width="1.2"/>')
        svg.add(f'<rect x="{px}" y="{y}" width="{pw}" height="{ph}" fill="#eef2ff" stroke="#4338ca" stroke-width="1.2"/>')
        svg.text(px + 14, y + 26, f"Phân hệ {name}", 14, 700, fill="#312e81")
        svg.text(px + 14, y + 46, svc, 12, fill="#4338ca")
        for j, t in enumerate(lines):
            svg.text(px + 14, y + 66 + 16 * j, t, 12, fill="#374151")

    actors = [("THU_KHO", "Thủ kho", 90, ["K", "M", "B", "V"]), ("MUA_HANG", "Mua hàng", 270, ["M"]),
              ("BAN_HANG", "Bán hàng", 450, ["B", "V"]), ("QUAN_LY", "Quản lý", 630, ["M", "R"]),
              ("KE_TOAN", "Kế toán", 810, ["R"])]
    # Mỗi phân hệ có các điểm cắm phân bố đều theo thứ tự tác nhân để giảm giao cắt
    incoming = {k: [] for k in pkg_y}
    for code, _, hy, pkgs in actors:
        for k in pkgs:
            incoming[k].append(code)
    ax = 230
    for code, name, hy, pkgs in actors:
        for k in pkgs:
            slots = incoming[k]
            ty = pkg_y[k] + ph * (slots.index(code) + 1) / (len(slots) + 1)
            svg.line(ax + 24, hy + 34, px, ty)
    # Tác nhân bên phải: Người nhận hàng -> Vận chuyển (UC-V9), ADMIN -> Tài khoản (UC-A3)
    rx_ = 1070
    right = [("Người nhận hàng", "(bên ngoài)", "V"), ("Quản trị viên", "(ADMIN)", "A")]
    for name, code, k in right:
        hy = pkg_y[k] - 20
        svg.line(rx_ - 24, hy + 34, px + pw, pkg_y[k] + ph / 2)
        svg.actor(rx_, hy, name, code)
    for code, name, hy, _ in actors:
        svg.actor(ax, hy, name, f"({code})")
    for i, n in enumerate(notes):
        svg.text(20, notes_y + 18 * i, n, 12, fill="#374151")
    svg.save("01-tong-quan.svg")


def main():
    actor_hierarchy()
    overview()

    user = ("USER", "Người dùng nội bộ", "(trừu tượng)", "L", True)
    subsystem("02-tai-khoan.svg", "Phân hệ Tài khoản và bảo mật (auth-service, API gateway)",
              "Tài khoản và bảo mật",
              [user, ("ADMIN", "Quản trị viên", "(ADMIN)", "L", False)],
              [("UC-A1", "Đăng nhập", ["USER"]),
               ("UC-A2", "Xem vai trò và quyền của mình", ["USER"]),
               ("UC-A3", "Tạo tài khoản và gán vai trò", ["ADMIN"])],
              notes=["UC-A1 là điều kiện tiên quyết của mọi use case khác (tiền điều kiện \"đã đăng nhập\"), "
                     "không vẽ «include» lặp ở từng use case."])

    subsystem("03-danh-muc-kho.svg", "Phân hệ Danh mục và kho (catalog-service, inventory-service)",
              "Danh mục và kho",
              [("THU_KHO", "Thủ kho", "(THU_KHO)", "L", False), user],
              [("UC-K1", "Quản lý vật tư", ["THU_KHO"]),
               ("UC-K2", "Quản lý kho", ["THU_KHO"]),
               ("UC-K3", "Nhập kho lẻ (không theo đơn)", ["THU_KHO"]),
               ("UC-K4", "Xuất kho lẻ (không theo đơn)", ["THU_KHO"]),
               ("UC-K6", "Ghi chứng từ kho", []),
               ("UC-K5", "Tra cứu tồn kho, cảnh báo tồn thấp", ["USER"])],
              relations=[("include", "UC-K3", "UC-K6", ""), ("include", "UC-K4", "UC-K6", "")],
              notes=["UC-K6 là năng lực của inventory-service, được UC-K3, UC-K4 và cả UC-M5, UC-B4, UC-B11 tái sử dụng."])

    subsystem("04-mua-hang.svg", "Phân hệ Mua hàng (purchasing-service)", "Mua hàng",
              [("MUA_HANG", "Mua hàng", "(MUA_HANG)", "L", False),
               ("QUAN_LY", "Quản lý", "(QUAN_LY)", "L", False),
               ("THU_KHO", "Thủ kho", "(THU_KHO)", "L", False)],
              [("UC-M1", "Quản lý nhà cung cấp", ["MUA_HANG"]),
               ("UC-M2", "Lập đơn mua", ["MUA_HANG"]),
               ("UC-M6", "Hủy đơn mua", ["MUA_HANG"]),
               ("UC-M3", "Xác nhận đơn mua", ["MUA_HANG"]),
               ("UC-M4", "Duyệt / từ chối đơn mua", ["QUAN_LY"]),
               ("UC-M5", "Nhận hàng theo đơn", ["THU_KHO"])],
              relations=[("extend", "UC-M4", "UC-M3", "[tổng tiền > hạn mức]"),
                         ("include", "UC-M5", "UC-K6", "")],
              external=("Phân hệ Danh mục và kho", [("UC-K6", "Ghi chứng từ kho")]))

    subsystem("05-ban-hang.svg", "Phân hệ Bán hàng (sales-service)", "Bán hàng",
              [("BAN_HANG", "Bán hàng", "(BAN_HANG)", "L", False),
               ("THU_KHO", "Thủ kho", "(THU_KHO)", "L", False)],
              [("UC-B1", "Quản lý khách hàng", ["BAN_HANG"]),
               ("UC-B2", "Lập đơn bán", ["BAN_HANG"]),
               ("UC-B5", "Hủy đơn bán", ["BAN_HANG"]),
               ("UC-B3", "Gửi đơn bán", ["BAN_HANG"]),
               ("UC-B8", "Xem, mở khóa mã nhận hàng", ["BAN_HANG"]),
               ("UC-B12", "In phiếu soạn, phiếu giao, hóa đơn", ["BAN_HANG", "THU_KHO"]),
               ("UC-B9", "Xác nhận khách đã nhận (tự lấy)", ["BAN_HANG", "THU_KHO"]),
               ("UC-B10", "Kiểm mã nhận hàng", []),
               ("UC-B7", "Soạn hàng có quét mã", ["THU_KHO"]),
               ("UC-B6", "Hoàn tác giao hàng (bù trừ)", []),
               ("UC-B4", "Giao hàng theo đơn (xuất kho)", ["THU_KHO"]),
               ("UC-B11", "Nhập lại hàng hoàn (hoàn kho)", ["THU_KHO"])],
              relations=[("include", "UC-B3", "UC-K5", ""), ("include", "UC-B9", "UC-B10", ""),
                         ("extend", "UC-B6", "UC-B4", "[một dòng xuất thất bại]"),
                         ("include", "UC-B4", "UC-K6", ""), ("include", "UC-B11", "UC-K6", "")],
              external=("Phân hệ Danh mục và kho", [("UC-K5", "Tra cứu tồn kho"), ("UC-K6", "Ghi chứng từ kho")]),
              notes=["Soạn xong (UC-B7) là tiền điều kiện của UC-B4: chưa quét đủ hàng thì chưa xuất kho được.",
                     "UC-B10 và UC-B11 còn được phân hệ Vận chuyển gọi (UC-V6, UC-V7) bằng token dịch vụ, xem Hình 19.",
                     "UC-B11 thủ kho bấm tay chỉ với đơn khách tự lấy; đơn có vận đơn thì hoàn kho đi qua UC-V7."])

    subsystem("07-van-chuyen.svg", "Phân hệ Vận chuyển (shipping-service)", "Vận chuyển",
              [("THU_KHO", "Thủ kho", "(THU_KHO)", "L", False),
               ("BAN_HANG", "Bán hàng", "(BAN_HANG)", "L", False),
               ("NGUOI_NHAN", "Người nhận hàng", "(bên ngoài)", "L", False)],
              [("UC-V1", "Quản lý xe giao hàng", ["THU_KHO"]),
               ("UC-V2", "Lập vận đơn", ["THU_KHO"]),
               ("UC-V3", "In nhãn kiện có mã QR", ["THU_KHO"]),
               ("UC-V4", "Quét nhãn kiện lên xe", ["THU_KHO"]),
               ("UC-V8", "Mô phỏng hãng vận chuyển", ["THU_KHO"]),
               ("UC-V7", "Báo hoàn về kho", []),
               ("UC-V5", "Cập nhật hành trình giao", ["THU_KHO", "BAN_HANG"]),
               ("UC-V6", "Báo giao thành công", []),
               ("UC-V9", "Tra cứu vận đơn công khai", ["NGUOI_NHAN"])],
              relations=[("extend", "UC-V2", "UC-B4", "[giao bằng xe hoặc hãng]"),
                         ("extend", "UC-V6", "UC-V5", "[đọc đúng mã 6 số]"),
                         ("extend", "UC-V7", "UC-V5", "[hoàn về]"),
                         ("include", "UC-V6", "UC-B10", ""), ("include", "UC-V7", "UC-B11", "")],
              external=("Phân hệ Bán hàng", [("UC-B4", "Giao hàng theo đơn"), ("UC-B10", "Kiểm mã nhận hàng"),
                                             ("UC-B11", "Nhập lại hàng hoàn")]),
              notes=["Chưa quét đủ nhãn kiện (UC-V4) thì UC-V5 không cho xe xuất phát; nhãn của đơn khác bị chặn.",
                     "UC-V8 chỉ để demo: thủ kho bấm thay hãng, hành trình cũng kết thúc bằng UC-V6 hoặc UC-V7.",
                     "Mã nhận hàng chỉ nằm ở sales; shipping hỏi sales qua UC-B10, không lưu mã. Khách tự lấy thì không có vận đơn."])

    subsystem("06-bao-cao.svg", "Phân hệ Báo cáo và phân tích (reporting-service)", "Báo cáo và phân tích",
              [("QUAN_LY", "Quản lý", "(QUAN_LY)", "L", False), ("KE_TOAN", "Kế toán", "(KE_TOAN)", "R", False)],
              [("UC-R1", "Xem tổng quan và việc tồn đọng", ["QUAN_LY", "KE_TOAN"]),
               ("UC-R2", "Phân tích bán hàng", ["QUAN_LY", "KE_TOAN"]),
               ("UC-R3", "Phân tích tồn kho", ["QUAN_LY", "KE_TOAN"]),
               ("UC-R4", "Đánh giá nhà cung cấp", ["QUAN_LY", "KE_TOAN"])],
              notes=["Thủ kho, Mua hàng, Bán hàng không có quyền xem báo cáo (dữ liệu tài chính).",
                     "Đơn đã hoàn kho không tính vào doanh thu."])


if __name__ == "__main__":
    main()
