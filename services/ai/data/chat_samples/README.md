# Mẫu FAQ và chọn lịch của Hưng

Dùng hai tệp này để thử giao tiếp giữa AI Service và Web tại thời điểm giả lập **12:00 ngày 20/05/2027, giờ Việt Nam**. Toàn bộ tên, mã, phí và lịch là giả. Các mẫu do AI soạn, chưa duyệt. Không nhập vào Neon, lập chỉ mục, huấn luyện hoặc tính vào bộ đánh giá độc lập.

## Bốn câu cần rà soát

[faq.json](faq.json) có một câu mỗi nhóm. Khoảng hiệu lực giả lập tính từ `valid_from` đến trước `valid_to`. Trường `source` ghi người soạn bằng AI, còn `source_ref` ghi căn cứ của nội dung.

| Mã | Căn cứ |
| --- | --- |
| SAMPLE-PAPERS | MP-01 giả định người đi khám mang giấy tờ tùy thân và chuẩn bị mã lịch hẹn. |
| SAMPLE-CHECKIN | [BRD](../../../../docs/HQH_Care_BRD_9_Service_v5_20261017.md) RL-08 về ngày hẹn, tình trạng lịch và phí. |
| SAMPLE-LOCATION | MP-02 giả định quầy tiếp nhận ở tầng trệt, bên phải cửa chính. |
| SAMPLE-QUEUE | BRD BR-13 và RL-08 về gọi lượt và giới hạn một vé FIRST cho mỗi lịch. |

MP-01 và MP-02 chỉ áp dụng trong ví dụ này. Hưng rà nội dung trước khi chuyển Huy kiểm tra chéo. Lượt hỏi giấy tờ minh họa cách hiển thị câu trả lời kèm nguồn khi có quy định được duyệt. Trạng thái của cả bốn bản nháp vẫn là `needs_review`.

## Đọc hội thoại

[conversation.json](conversation.json) dùng cấu trúc của [mẫu API chung](../../../../contracts/http/ai-examples/README.md). Mỗi phần tử chứa yêu cầu và phản hồi dự kiến. Đọc trực tiếp trong kiểm thử ngoại tuyến. Máy chủ `mock_api` của nhóm chưa nạp tệp này.

1. Tạo phiên, tìm lịch sau 17 giờ, dưới 300 nghìn. Hai thẻ C và D lần lượt có giờ 17:30 và 18:00.
2. Hỏi giấy tờ. Phản hồi FAQ có `cards: []`. Giữ nguyên điều kiện và danh sách gợi ý trước đó.
3. Bỏ trần phí. Thay danh sách cũ bằng B, C, D với mã gợi ý mới. Hỏi lý do chọn B lúc 17:15.
4. Chọn thẻ thứ hai bằng `suggestion_id` mới của C. Phản hồi `HANDOFF` mô phỏng bước kiểm tra lại thành công. Web dùng thẻ duy nhất này để mở bước 2. Chưa giữ chỗ.
5. Gửi góp ý về tin FAQ, chỉ đồng ý cho rà soát.

Giá khác nhau của B, C, D cho cùng dịch vụ chỉ để thử hiển thị và hai ngưỡng trong [kịch bản A–D](../../tests/README.md). Khi tích hợp, dùng giá theo dịch vụ và thời điểm từ Catalog. Kiểm thử này không gọi Catalog, Appointment, Neon hoặc mô hình.

## Chạy bằng Git Bash từ services/ai

```bash
./.venv/Scripts/python.exe -m pytest tests/test_chat_samples.py -q
(cd ../../apps/web && npm test -- tests/hung-chat-samples.test.ts)
```

Python đối chiếu từng lượt với OpenAPI và schema của AI Service. Web kiểm tra URL và dữ liệu chuyển trang qua hàm `bookingTarget` có sẵn. Bước kiểm tra thao tác bấm thẻ trong ChatWidget sẽ dùng lại bộ mẫu này.
