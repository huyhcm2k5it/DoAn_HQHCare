"""Add Vietnamese context to the input of the frozen M3 encoder only."""

import re

# A phrase can contribute several topics. None of them is a predicted intent.
# Keep the order stable because the encoder consumes the resulting sentence.
_TOPICS = {
    "vị trí": (
        r"ở đâu|chỗ nào|nơi nào|phía nào|đi đâu|đến đâu|tới đâu|lối|cổng"
        r"|đường|tầng|lầu|địa chỉ|bản đồ|vị trí|tòa nhà|bãi xe|chi nhánh"
        r"|sảnh|quận|khu nào|dãy nào|số mấy|quầy|phòng (?:nào|số)"
    ),
    "chi phí": (
        r"giá|phí|tiền|phụ thu|mức thu|đắt|rẻ|tốn|bao nhiêu|nhiêu|ngân sách"
        r"|nghìn|ngàn|đồng|\d+k"
    ),
    "chuyên khoa": (r"khoa|dịch vụ|gói|xét nghiệm|siêu âm|nội soi|có (?:nhận )?khám"),
    "nhân viên y tế": (r"bác sĩ|bác sỹ|bs|chuyên gia"),
    "thời gian": (
        r"hôm nay|mai|mốt|tuần|thứ (?:hai|ba|tư|năm|sáu|bảy)|chủ nhật|ngày"
        r"|sáng|chiều|trưa|tối|giờ|\d+h\d*|\d+:\d+|\d+/\d+"
    ),
    "lịch trống": (
        r"tìm(?! hiểu)|(?:tra|xem) (?:lịch|giờ)|rảnh|(?:còn|có) (?:suất|giờ"
        r"|chỗ|lịch|khung)|còn nhận|khi nào|lịch nào|xin lịch|trống"
        r"|sớm nhất|gần nhất|muộn nhất"
    ),
    "cách làm": (
        r"làm sao|cách|thế nào|ra sao|thủ tục|hướng dẫn|làm gì|cần gì"
        r"|cần (?:mang|đem)|bắt buộc|phải|bao lâu|hình thức"
    ),
    "hồ sơ": (
        r"phiếu|giấy|xác nhận|xác minh|mã|hồ sơ|tài khoản|bảo hiểm"
        r"|thanh toán|đăng ký|đăng nhập|hoàn tiền|trên web|lý do|đặt lại"
        r"|đã đặt"
    ),
    "điều chỉnh": (
        r"đổi|chuyển|thay|sửa|chỉnh|dời|giữ|thêm|giảm|tăng|nâng|hạ|nới"
        r"|tìm lại|cũng được"
    ),
    "bộ lọc": (
        r"lọc|ưu tiên|xếp|giới hạn|điều kiện|trần|chỉ (?:lấy|cần|giữ)"
        r"|tối đa"
    ),
    "loại bỏ": (r"bỏ|gỡ|xoá|xóa|không cần"),
    "chọn lựa": (r"chọn|chốt|lấy|bấm"),
    "phương án": (
        r"phương án|thẻ|gợi ý|đầu tiên|cuối cùng|ở giữa|trên cùng"
        r"|vừa (?:hiện|gửi|gợi ý)|trong danh sách|ở trên|dòng|màn hình"
    ),
    "kết thúc": (
        r"dừng|ngưng|ngừng|thoát|kết thúc|hủy|huỷ|đóng|tắt|tạm biệt"
        r"|hết nhu cầu|không .{1,32} nữa|(?:bữa|hôm) khác|tự xem|đây thôi"
        r"|tạm nghỉ|thoat"
    ),
    "bắt đầu lại": (
        r"reset|từ đầu|bắt đầu lại|tất cả|toàn bộ|(?:bỏ|xóa|xoá"
        r"|quên) (?:hết|sạch)|hoàn toàn"
    ),
}
_PATTERNS = [
    (topic, re.compile(r"\b(?:" + pattern + r")\b"))
    for topic, pattern in _TOPICS.items()
]

# These replacements are local to intent classification, never slot extraction.
_VALUES = [
    (re.compile(r"\b\d{1,2}(?:h(?:\d{1,2})?| giờ(?: \d{1,2})?|:\d{2})\b"), "giờ"),
    (re.compile(r"\b(?:ngày )?\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b"), "ngày"),
    (re.compile(r"\b\d+(?:[.,]\d+)? *(?:k|nghìn|ngàn|đồng|vnd|đ)\b"), "mức tiền"),
    (
        re.compile(
            r"\b(?:(?:chuyên )?khoa )?(?:tai mũi họng|tim mạch|da liễu|mắt|nhi|cơ xương khớp"
            r"|hô hấp|tiêu hóa|ngoại tổng quát|nội tổng quát)\b"
        ),
        "chuyên khoa",
    ),
]


def _context(text: str, *, tagged: bool = False) -> str:
    topics = [topic for topic, pattern in _PATTERNS if pattern.search(text)]
    for pattern, value in _VALUES:
        text = pattern.sub(value, text)
    if not topics:
        return text
    if tagged:
        return "chủ đề: " + ", ".join(topics) + ". " + text
    separator = " " if text.endswith((".", "?", "!")) else ". "
    return text + separator + ", ".join(topics)


def intent_context(texts: list[str]) -> list[str]:
    """Preserve the suffix format for previously trained joblib pipelines."""
    return [_context(text) for text in texts]


def tagged_intent_context(texts: list[str]) -> list[str]:
    """Give the frozen encoder a separate topic prefix before the utterance."""
    return [_context(text, tagged=True) for text in texts]
