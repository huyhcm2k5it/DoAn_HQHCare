# appointment

- **Purpose:** Appointment feature or service.
- **Owner:** Quan
- **Add or change:** Keep source code, configuration, migrations, and tests within this folder's scope.

## Tiếp nhận

Màn `/staff/reception` (`ReceptionQueue`) được tổ chức gọn thành **3 tab chính** và vẫn giữ tương thích các đường dẫn cũ:

- **Bàn tiếp đón (`tab=r01`, tự tương thích `tab=r03`):**
  - Tự động tải danh sách lịch hẹn trong ngày qua **AP-021 (`GET /api/v1/appointments`)** kèm 4 thẻ thống kê (`Tổng lịch`, `Chờ đến`, `Đã tiếp nhận`, `Vắng mặt`) và bộ lọc `Ngày khám` (mặc định hôm nay UTC+07), `Bác sĩ`, `Trạng thái`.
  - Giữ ranh giới dữ liệu Microservices: Appointment không lưu PII; giao diện giải tên/SĐT bệnh nhân theo `patientId` của trang hiện tại qua **PT-004 (`patientApi.getById`)** và cache cục bộ để tránh gọi trùng.
  - Vẫn hỗ trợ tra cứu nhanh theo tên, SĐT (`PT-002`) hoặc mã lịch UUID (`AP-011`).
  - Hiển thị badge màu tiếng Việt cho trạng thái thanh toán và lịch hẹn; phân biệt rõ nút `Check-in` (đủ điều kiện `CONFIRMED` + `PAID` + đúng ngày hẹn), `Đã nhận` và `Chi tiết`. Bấm thao tác mở hộp thoại đối chiếu & check-in ngay tại màn hình, giữ nguyên checklist 3 điều kiện, xử lý `409 VERSION_CONFLICT` và `Idempotency-Key`.
- **Đặt lịch hộ (`tab=r02`):** giữ nguyên luồng chọn hồ sơ và chuyển sang `AvailableSlots` (tương thích `returnTo=/staff/reception?tab=r02`).
- **Quản lý hàng chờ (`tab=r05`, tự tương thích `tab=r04`):** gộp theo dõi hàng chờ và điều phối vào cùng 1 màn 2 cột (`ReceptionWaitingQueue`), hiển thị số thứ tự chờ (`001`, `002`…) đi kèm mã phiếu `#8-ký-tự`, badge màu tiếng Việt, nhãn `Quay lại` cho vé `RETURN`, tên người khám, thanh đếm trạng thái trên trang và thao tác `Gọi số tiếp` / `Đánh dấu vắng` (có bước xác nhận).

Tiếp nhận xử lý `409 QUEUE_EMPTY` khi gọi số như trạng thái không có lượt chờ,
hiển thị thông báo tiếng Việt và tải lại hàng chờ. Lần gọi mới dùng khóa mới;
mất phản hồi giữ nguyên khóa để thử lại an toàn. Các lỗi khác vẫn hiển thị lỗi.

Hồi quy tiếp nhận: `tests/reception-desk.test.tsx`, `tests/reception-queue.test.tsx`,
`tests/demo-flow-fixes.test.tsx`, `tests/quan-flow-fixes.test.tsx`,
`tests/quan-four-fixes.test.tsx`, `tests/quan-six-fixes.test.tsx`.

## Tổng quan quản trị

`/staff/summary` dùng `AdminSummary`, yêu cầu STAFF có ADMIN trước khi tải số liệu.
Khung dùng chung header/menu quản trị với quyền, audit và báo cáo. Ngày được giữ
trong query `date` để refresh/deep link và mở `/staff/reports` cùng ngày.

AP-019 đọc riêng từng ngày trong tuần theo giờ Việt Nam. Lỗi một ngày hiển thị
dấu — và cho tải lại, không xóa các ngày đã tải được hoặc biến lỗi thành 0.
Các thẻ hoạt động lấy ngày đang chọn; từng cột giữ mốc đọc trong tooltip và
nhãn truy cập. Viện phí từ BI-010 và danh mục Catalog tải độc lập, có trạng thái
đang tải/lỗi/rỗng. Xóa ngày hoặc ngày không hợp lệ không gọi API; đổi ngày/rời
trang/đổi tài khoản hủy request cũ.

Adapter AP-019/BI-010 kiểm tra số nguyên không âm và mốc asOf hợp lệ trước khi
hiển thị. Công suất phòng khám, thời gian chờ và số ca chờ LAB chưa có API tổng
hợp; không suy ra từ queue count hoặc tỷ lệ hoàn tất lịch khám. Chốt phạm vi
đợt này: frontend theo API hiện có, giữ nguyên backend/contract.

Hồi quy tại `tests/hung-overview.test.tsx`, `tests/quan-contract-regression.test.tsx`
và `tests/hung-admin.test.tsx`. Kiểm thử dùng mock; nghiệm thu online là bước riêng.

Giao diện 4 thẻ KPI tổng quan và dải 5 lối tắt quản trị nhanh trên `/staff/summary`
được đồng bộ theo bộ token màu ngữ nghĩa (`app.css`) và bố cục thẻ viền đáy 3px,
tôn trọng `prefers-reduced-motion` và giữ nguyên logic đọc `AP-019` / `BI-010`.
