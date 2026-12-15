"""Phần dùng chung cho các trang in chứng từ (HTML in từ trình duyệt): kiểu chữ, khung trang, chữ ký,
định dạng tiền và đọc số tiền bằng chữ tiếng Việt."""

from html import escape

PRINT_CSS = """
body{font-family:"Times New Roman",serif;font-size:13pt;margin:18mm 16mm;color:#000}
.top{display:flex;justify-content:space-between;font-size:11pt}
h1{text-align:center;font-size:17pt;margin:14px 0 2px}.sub{text-align:center;margin:0 0 12px}
table{width:100%;border-collapse:collapse;margin:10px 0}th,td{border:1px solid #000;padding:4px 6px;font-size:11.5pt}
th{background:#eee}td.n{text-align:right}.sign{display:flex;justify-content:space-around;margin-top:24px;text-align:center}
.sign div{width:24%}.sign small{display:block;font-style:italic}.note{font-size:10pt;font-style:italic;margin-top:26px}
.box{border:1px solid #000;padding:6px 10px;margin:8px 0;font-size:11.5pt}
@media print{body{margin:12mm}}
"""


def page(title: str, body: str) -> str:
    return (f"<!doctype html><html lang=vi><head><meta charset=utf-8><title>{escape(title)}</title>"
            f"<style>{PRINT_CSS}</style></head><body>{body}</body></html>")


def signatures(*names: str) -> str:
    return '<div class="sign">' + "".join(f"<div><b>{escape(n)}</b><small>(Ký, họ tên)</small></div>" for n in names) + "</div>"


def money(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def qty(v: float) -> str:
    return f"{v:,.3f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_GROUPS = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ"]


def _three(n: int, full: bool) -> str:
    """Đọc một nhóm 3 chữ số. full=True khi nhóm không đứng đầu (đọc cả "không trăm", "linh")."""
    h, t, u = n // 100, n // 10 % 10, n % 10
    out = []
    if full or h:
        out.append(f"{_DIGITS[h]} trăm")
    if t == 0:
        if u and (full or h):
            out.append("linh")
    elif t == 1:
        out.append("mười")
    else:
        out.append(f"{_DIGITS[t]} mươi")
    if u:
        if u == 1 and t >= 2:
            out.append("mốt")
        elif u == 5 and t >= 1:
            out.append("lăm")
        elif u == 4 and t >= 2:
            out.append("tư")
        else:
            out.append(_DIGITS[u])
    return " ".join(out)


def money_words(amount: float) -> str:
    """Số tiền bằng chữ như trên chứng từ: 8.060.000 → "Tám triệu không trăm sáu mươi nghìn đồng"."""
    n = int(round(amount))
    if n == 0:
        return "Không đồng"
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    parts, started = [], False
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        text = _three(g, full=started)
        parts.append(f"{text} {_GROUPS[i]}".strip())
        started = True
    s = " ".join(parts)
    return s[0].upper() + s[1:] + " đồng"
