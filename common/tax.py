"""Thuế giá trị gia tăng (GTGT) cho hàng bán ra.

Căn cứ:
- Luật Thuế GTGT số 48/2024/QH15: thuế suất 0%, 5%, 10%. Vật liệu xây dựng thông thường chịu 10%.
- Nghị quyết 204/2025/QH15 và Nghị định 174/2025/NĐ-CP: giảm từ 10% còn 8% từ 01/7/2025 đến hết 31/12/2026,
  trừ hàng tại Phụ lục I, II, III (viễn thông, tài chính, bất động sản, SẢN PHẨM KIM LOẠI, SẢN PHẨM KHAI KHOÁNG
  trừ than, hàng chịu thuế tiêu thụ đặc biệt, công nghệ thông tin...).

Mỗi vật tư lưu thuế suất gốc (vat_rate) và cờ được giảm (vat_reducible). Thuế suất áp dụng tính theo ngày:
hết 31/12/2026 thì tự về 10% mà không phải sửa danh mục. Nếu Quốc hội gia hạn, chỉ cần đổi REDUCED_TO.

Đơn giá trong hệ thống là giá CHƯA thuế. Doanh thu, lợi nhuận gộp trong báo cáo tính trên giá chưa thuế;
tiền thuế là khoản thu hộ ngân sách, không phải doanh thu.
"""

import os
from datetime import date
from typing import Iterable, Optional

BASE_RATES = (0, 5, 10)
REDUCED_RATE = 8
REDUCED_FROM = date(2025, 7, 1)
REDUCED_TO = date(2026, 12, 31)
REDUCTION_BASIS = "Nghị quyết 204/2025/QH15, Nghị định 174/2025/NĐ-CP"


def today() -> date:
    """Ngày tính thuế. VAT_TODAY=YYYY-MM-DD dùng để chạy thử, ví dụ xem hóa đơn sau 31/12/2026."""
    forced = os.getenv("VAT_TODAY")
    return date.fromisoformat(forced) if forced else date.today()


def as_date(value: Optional[str]) -> date:
    """Ngày lấy từ cột 'YYYY-MM-DD HH:MM:SS'; trống thì lấy hôm nay."""
    return date.fromisoformat(value[:10]) if value else today()


def reduction_active(on: date) -> bool:
    return REDUCED_FROM <= on <= REDUCED_TO


def effective_rate(base: int, reducible: bool, on: date) -> int:
    """Thuế suất áp dụng: 10% được giảm còn 8% trong thời gian giảm, hàng thuộc Phụ lục I giữ 10%."""
    if base == 10 and reducible and reduction_active(on):
        return REDUCED_RATE
    return base


def summarize(lines: Iterable[tuple[float, int]]) -> dict:
    """lines: (thành tiền chưa thuế, thuế suất). Tiền thuế tính theo từng mức thuế suất rồi làm tròn đồng,
    như cách ghi tổng hợp trên hóa đơn GTGT có nhiều thuế suất."""
    groups: dict[int, float] = {}
    for amount, rate in lines:
        groups[rate] = groups.get(rate, 0.0) + amount
    rows = [{"rate": r, "amount": round(a), "vat": round(a * r / 100)} for r, a in sorted(groups.items(), reverse=True)]
    subtotal = sum(x["amount"] for x in rows)
    vat = sum(x["vat"] for x in rows)
    return {"subtotal": subtotal, "vat": vat, "total": subtotal + vat, "by_rate": rows}


def rate_label(rate: int) -> str:
    return f"{rate}%"


def reduction_note(rates_used: Iterable[int], on: date) -> str:
    """Dòng ghi chú khi chứng từ có hàng áp dụng thuế suất đã giảm."""
    if REDUCED_RATE in set(rates_used) and reduction_active(on):
        return (f"Hàng ghi thuế suất 8% đã được giảm 2% theo {REDUCTION_BASIS} "
                f"(áp dụng từ {REDUCED_FROM:%d/%m/%Y} đến hết {REDUCED_TO:%d/%m/%Y}). "
                "Sản phẩm kim loại và sản phẩm khai khoáng (Phụ lục I) không được giảm, giữ 10%.")
    return ""
