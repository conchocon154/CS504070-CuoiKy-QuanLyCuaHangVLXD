"""Quy tắc mã dùng chung cho mọi dịch vụ.

Hệ thống có ba loại định danh, mỗi loại một việc:

1. Khóa nội bộ `id` (số tự tăng): chỉ máy dùng. Các dịch vụ tham chiếu nhau bằng khóa này,
   ví dụ dòng đơn mua lưu `item_id`, không lưu mã chữ.
2. Mã nghiệp vụ `code` (XM-PCB40, KHO-01, NCC-01...): người dùng đọc, in lên nhãn, chứng từ.
   Duy nhất trong dịch vụ sở hữu, không đổi sau khi tạo, không tái sử dụng.
3. Mã vạch của nhà sản xuất (GTIN/EAN): tùy chọn, chỉ để quét và tra ra vật tư.

Số chứng từ (đơn mua, đơn bán) do hệ thống tự cấp theo dạng <TIỀN TỐ>-<NĂM>-<SỐ THỨ TỰ>.
"""

import re
import sqlite3
from datetime import datetime
from typing import Annotated, Optional

from pydantic import AfterValidator, BeforeValidator

CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._-]*$")
CODE_RULE = "chỉ gồm chữ không dấu, số và các ký tự - _ . ; bắt đầu bằng chữ hoặc số; không có khoảng trắng"


def normalize_code(raw: str) -> str:
    """Chuẩn hóa mã nghiệp vụ: bỏ khoảng trắng hai đầu, đổi chữ hoa, rồi kiểm tra ký tự.

    Chặn chữ có dấu và khoảng trắng giữa mã, vì "ỐNG 27" và "ONG-27" nhìn giống nhau
    nhưng là hai mã khác nhau, gõ hoặc quét lại rất dễ sai.
    """
    code = raw.strip().upper()
    if not CODE_PATTERN.match(code):
        raise ValueError(f"Mã '{raw}' không hợp lệ: {CODE_RULE}")
    return code


def gtin_check_digit(body: str) -> int:
    """Chữ số kiểm tra GS1 (Mod 10) cho phần thân của GTIN, tính từ phải sang trái với trọng số 3, 1, 3, 1..."""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10


def normalize_gtin(raw: Optional[str]) -> Optional[str]:
    """Kiểm tra mã vạch GTIN-8/12/13/14. Chữ số cuối phải khớp chữ số kiểm tra.

    Khớp chữ số kiểm tra chỉ chứng minh số được đọc hoặc gõ đúng, không chứng minh mã đã đăng ký với GS1.
    """
    if raw is None:
        return None
    value = raw.strip()
    if value == "":
        return None
    if not value.isdigit() or len(value) not in (8, 12, 13, 14):
        raise ValueError("Mã vạch phải là GTIN gồm 8, 12, 13 hoặc 14 chữ số")
    if gtin_check_digit(value[:-1]) != int(value[-1]):
        raise ValueError(f"Mã vạch {value} sai chữ số kiểm tra (đọc hoặc gõ nhầm)")
    return value


def _strip_if_str(v):
    return v.strip() if isinstance(v, str) else v


def normalize_optional_code(raw: str) -> str:
    """Như normalize_code nhưng cho phép để trống: dùng cho số lô, vị trí kệ."""
    return normalize_code(raw) if raw and raw.strip() else ""


# Kiểu dùng trong model Pydantic: tự chuẩn hóa, sai thì trả 422
MasterCode = Annotated[str, BeforeValidator(_strip_if_str), AfterValidator(normalize_code)]
OptionalCode = Annotated[str, AfterValidator(normalize_optional_code)]
Gtin = Annotated[Optional[str], AfterValidator(normalize_gtin)]


def next_doc_number(conn: sqlite3.Connection, prefix: str, year: Optional[int] = None) -> str:
    """Cấp số chứng từ liên tục theo năm, ví dụ PO-2026-00001.

    Bộ đếm nằm cùng DB và cùng giao dịch với đơn: tạo đơn lỗi thì bộ đếm cũng hoàn tác, nên không nhảy số.
    Một câu lệnh UPSERT ... RETURNING tăng và đọc số trong một bước, hai yêu cầu đồng thời không lấy trùng số.
    """
    year = year or datetime.now().year
    conn.execute(
        "CREATE TABLE IF NOT EXISTS doc_sequences (prefix TEXT NOT NULL, year INTEGER NOT NULL, "
        "last INTEGER NOT NULL, PRIMARY KEY (prefix, year))"
    )
    row = conn.execute(
        "INSERT INTO doc_sequences (prefix, year, last) VALUES (?, ?, 1) "
        "ON CONFLICT (prefix, year) DO UPDATE SET last = last + 1 RETURNING last",
        (prefix, year),
    ).fetchone()
    return f"{prefix}-{year}-{row[0]:05d}"


# ---------- Tự sinh mã vật tư ----------
# Người dùng nhập tên hàng; hệ thống đặt mã <NHÓM>-<số thứ tự 4 chữ số>, ví dụ XM-0001.
# Nhóm đoán từ tên hàng (rồi tới nhóm hàng), theo bảng dưới. Không khớp nhóm nào thì dùng VT.

def plain_text(raw: str) -> str:
    """Bỏ dấu tiếng Việt, đổi đ thành d, chữ thường, ký tự lạ thành khoảng trắng."""
    import unicodedata
    s = unicodedata.normalize("NFD", raw or "")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def name_key(name: str, unit: str = "") -> str:
    """Khóa so trùng: tên và đơn vị bỏ dấu, bỏ khoảng trắng, ký tự nối.

    "Xi măng PCB40 bao 50 kg" và "xi mang pcb 40  bao 50kg" cho cùng một khóa, nên nhập lại
    cùng một món hàng không sinh thêm mã thứ hai.
    """
    return plain_text(name).replace(" ", "") + "|" + plain_text(unit).replace(" ", "")


PREFIX_RULES = [
    ("xi mang", "XM"), ("vua", "VUA"), ("keo", "KEO"), ("son", "SON"), ("thep", "THEP"), ("sat", "THEP"),
    ("cat", "CAT"), ("da", "DA"), ("gach", "GACH"), ("ngoi", "NGOI"), ("ton", "TON"), ("ong", "ONG"),
    ("co", "PKO"), ("te", "PKO"), ("van", "VAN"), ("day dien", "DAY"), ("day", "DAY"), ("cap", "CAP"),
    ("aptomat", "CB"), ("cb", "CB"), ("cong tac", "DIEN"), ("o cam", "DIEN"), ("bong den", "DEN"),
    ("den", "DEN"), ("bu long", "OC"), ("oc", "OC"), ("vit", "OC"), ("dinh", "DINH"), ("kinh", "KINH"),
    ("go", "GO"),
]


def code_prefix(name: str, category: str = "") -> str:
    """Tiền tố mã theo tên hàng, sau đó theo nhóm hàng. So theo cả từ, ví dụ "dây" khác "đá"."""
    for text in (name, category):
        words = f" {plain_text(text)} "
        for phrase, prefix in PREFIX_RULES:
            if f" {phrase} " in words:
                return prefix
    return "VT"


def next_item_code(conn: sqlite3.Connection, prefix: str) -> str:
    """Cấp mã kế tiếp của nhóm, bỏ qua số đã có người đặt tay. Gọi trong cùng giao dịch với lệnh thêm vật tư."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS code_sequences (prefix TEXT PRIMARY KEY, last INTEGER NOT NULL)"
    )
    while True:
        row = conn.execute(
            "INSERT INTO code_sequences (prefix, last) VALUES (?, 1) "
            "ON CONFLICT (prefix) DO UPDATE SET last = last + 1 RETURNING last",
            (prefix,),
        ).fetchone()
        code = f"{prefix}-{row[0]:04d}"
        if conn.execute("SELECT 1 FROM items WHERE code = ?", (code,)).fetchone() is None:
            return code


def _blank_to_none(v):
    if isinstance(v, str) and not v.strip():
        return None
    return v.strip() if isinstance(v, str) else v


# Mã vật tư tùy chọn: bỏ trống thì hệ thống tự sinh; có gõ thì vẫn kiểm theo quy tắc như MasterCode
AutoCode = Annotated[Optional[str], BeforeValidator(_blank_to_none),
                     AfterValidator(lambda v: normalize_code(v) if v else None)]
