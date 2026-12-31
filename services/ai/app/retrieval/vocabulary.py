"""Versioned Vietnamese FAQ query vocabulary. Never rewrite the returned content."""

import re

from app.nlu.features import normalize

# Match whole phrases in one pass. Do not fold accents on the entire query:
# words such as "mắt" and "mặt" must remain distinct.
_ALIASES = {
    "bot": "trợ lý",
    "chatbot": "trợ lý",
    "ko": "không",
    "người nhà": "người thân",
    "cuộc hẹn": "lịch hẹn",
    "dời lịch": "đổi lịch",
    "dời giờ": "đổi giờ",
    "trả tiền": "thanh toán",
    "trả phí": "thanh toán",
    "qua web": "trực tuyến",
    "đem": "mang",
    "tại sao": "lý do",
    "vì sao": "lý do",
    "đề xuất": "gợi ý",
    "kín chỗ": "đầy",
    "hết chỗ": "đầy",
    "bản chạy thử": "demo",
    "xác nhận có mặt": "check-in",
    "check in": "check-in",
    "chứng từ": "biên nhận",
    "cửa vào": "cửa chính",
    "bàn tiếp nhận": "quầy tiếp nhận",
    "tiền hoàn": "hoàn tiền",
    "vào đâu": "ở đâu",
    "chỗ nào": "ở đâu",
    "mat khau": "mật khẩu",
    "dang nhap": "đăng nhập",
    "dang ky": "đăng ký",
    "dang xuat": "đăng xuất",
    "khoi phuc": "khôi phục",
    "ho so": "hồ sơ",
    "lich hen": "lịch hẹn",
    "dat lich": "đặt lịch",
    "doi lich": "đổi lịch",
    "huy lich": "hủy lịch",
    "thanh toan": "thanh toán",
    "quay thu ngan": "quầy thu ngân",
    "ban tiep nhan": "quầy tiếp nhận",
    "quay tiep nhan": "quầy tiếp nhận",
    "cua vao": "cửa chính",
    "cua chinh": "cửa chính",
    "nha thuoc": "nhà thuốc",
}
_PATTERN = re.compile(r"\b(?:" + "|".join(map(re.escape, _ALIASES)) + r")\b")


def normalize_query(text: str) -> str:
    # Keep sentence boundaries for the long-query splitter.
    return "\n".join(
        _PATTERN.sub(lambda m: _ALIASES[m[0]], normalize(line))
        for line in text.splitlines()
    )
