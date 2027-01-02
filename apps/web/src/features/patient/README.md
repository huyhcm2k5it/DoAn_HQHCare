# patient

- **Purpose:** Patient feature or service.
- **Owner:** Quan
- **Add or change:** Keep source code, configuration, migrations, and tests within this folder's scope.

## Trang chủ Bệnh nhân (`/patient/home`)

- Áp dụng bố cục cổng dịch vụ y tế theo chuẩn **UI/UX Pro Max** (`PatientHome.tsx`, `patient-home.css`):
  - Hero xanh y tế (`--hero-start` → `--hero-end`, `#005983 → #0891B2`), tiêu đề trực tiếp và nút gợi ý **Hỏi trợ lý AI** (kích hoạt nút `.hqh-chat-launch` của `ChatWidget` nếu đang mở, tự dự phòng chuyển sang `/patient/appointments/new`).
  - Lưới **4×2 gồm 8 thẻ tiện ích** (`Đặt lịch khám`, `Lịch khám của tôi`, `Hồ sơ sức khỏe`, `Kết quả xét nghiệm`, `Đơn thuốc đã ký`, `Trạng thái cấp thuốc`, `Viện phí & biên nhận`, `Thông báo`), dùng Lucide SVG nền pastel và viền đáy 3px theo màu ngữ nghĩa.
  - Cột phải dạng khung dọc hiển thị **Lịch khám sắp tới** (hoặc lời mời đăng nhập / đặt lịch ngay khi chưa có lịch).
  - Responsive 4→2→1 cột (chuyển thành thẻ hàng ngang gọn trên mobile `≤ 640px`), hỗ trợ `prefers-reduced-motion`.

Hồi quy tại `tests/patient-home.test.tsx`, `tests/patient-pages.test.tsx` và `tests/quan-presentation.test.tsx`.
