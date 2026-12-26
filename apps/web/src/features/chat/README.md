# Trợ lý trên Web bệnh nhân

Hưng phụ trách giao diện React và TypeScript. Quân gắn `ChatWidget` vào `AppLayoutContent` trong [App.tsx](../../app/App.tsx) cho người dùng đã đăng nhập với vai trò `PATIENT`. Huy cung cấp [hợp đồng và mẫu API](../../../../../contracts/http/ai-examples/).

## Kiểm tra widget bệnh nhân

[PatientChat](../../app/PatientChat.tsx) tự nạp [ChatWidget](ChatWidget.tsx) qua [index.ts](index.ts) khi tài khoản có vai trò `PATIENT`. Bấm **Hỏi trợ lý** để mở. Tin đầu tiên mới tạo phiên. Nút **Kết thúc trò chuyện** hoặc phím Escape xóa hội thoại trên trình duyệt và hủy yêu cầu đang chờ. **Tự tìm lịch khám** mở bộ lọc thủ công.

Chạy từ `apps/web` trong Git Bash.

```bash
npm run typecheck
npm test -- tests/hung-ai-chat.test.tsx tests/hung-chat-samples.test.ts tests/quan-chat.test.tsx tests/quan-ai-handoff.test.tsx
```

Nếu Vitest đã lưu bản `PatientChat` trước khi có `index.ts`, thêm `--no-fsModuleCache` sau `npm test --` để kiểm tra lại.

[Bài kiểm thử widget](../../../tests/hung-ai-chat.test.tsx) truyền transport giả vào thành phần của Quân và phát lại [hội thoại mẫu](../../../../../services/ai/data/chat_samples/conversation.json). Sau câu hỏi giấy tờ, hai thẻ còn nguyên. Khi bỏ giới hạn phí, ba thẻ mới thay thế danh sách cũ. Bấm thẻ thứ hai gửi mã gợi ý mới của lịch 17:30. Chỉ khi nhận đúng thẻ trong `HANDOFF`, widget mới gọi callback.

Trên Web, widget gọi Gateway qua transport được truyền vào. Khi Envoy hoặc AI Service chưa sẵn sàng, dùng **Tự tìm lịch khám**. Các ca tự động dùng transport mô phỏng. Việc lưu trên Neon và xác minh lịch qua dịch vụ thật chờ ghép nhóm.

Mở **Góp ý** bên dưới một câu trả lời. Hai ô đồng ý mặc định bỏ chọn. Cho phép xem xét mới nhập được nội dung sửa và có thể chọn thêm quyền huấn luyện. Bỏ quyền xem xét sẽ xóa nội dung sửa trong biểu mẫu và bỏ quyền huấn luyện. Chọn **Cập nhật góp ý** để gửi thay đổi cho chính `message_id` đó. Đóng biểu mẫu chưa ghi thay đổi lên máy chủ.

**Gửi lại** giữ nguyên mã yêu cầu khi chưa nhận được kết quả. **Tra lại** tạo lượt mới, dùng câu hỏi cũ và ngữ cảnh mới nhất. Nút này chỉ hiện khi hàm `isFaqUnavailable` được truyền vào và xác nhận lượt cuối gặp lỗi nguồn FAQ. Hợp đồng 1.2.0 dùng chung `DATA_UNAVAILABLE` cho nhiều tình huống nên đang để trống hàm này ở ứng dụng chính. Ca kiểm thử có truyền tín hiệu mô phỏng.

## Hưng · Gửi tin, nhận thẻ và phản hồi

- `api.ts` và `types.ts` dùng transport có sẵn cho ba API chat. Giữ nguyên `request_id` khi gửi lại cùng tin. Khi chọn thẻ, gửi mã thẻ và phiên bản ngữ cảnh theo hợp đồng đã thống nhất.
- `useChat.ts` và `ChatWidget.tsx` quản lý phiên, bỏ phản hồi đến muộn và xóa trạng thái khi đăng xuất hoặc đổi tài khoản.
- `SlotCard.tsx`, `Feedback.tsx` và `chat.css` hiển thị tối đa ba thẻ **Chưa giữ chỗ**, nhận phản hồi theo tin và giữ lối tìm lịch thủ công.
- `index.ts` xuất `ChatWidget` và kiểu `Handoff`. Chỉ gọi `onHandoff` sau khi AI Service kiểm tra lại phiên, thẻ, giá và chỗ rồi trả `HANDOFF`.

## Quân · Chuyển sang đặt lịch

Mở [AvailableSlots.tsx](../appointment/pages/AvailableSlots.tsx) tại `/patient/appointments/new` với `step=2`, `departmentId`, `serviceId`, `doctorId`, `date` và `slotId`. Kiểm tra cả bác sĩ nằm ở trang sau và lịch vừa hết chỗ. Khi giá thay đổi, yêu cầu chọn lại. Chat không tự gọi `createHold`.

Hưng kiểm thử widget và Quân kiểm thử chuyển trang trong [tests](../../../tests/). Đối chiếu [luồng nghiệm thu](../../../../../services/ai/tests/) khi ghép mã.
