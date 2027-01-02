# pharmacy

- **Purpose:** Pharmacy feature or service.
- **Owner:** Quan
- **Add or change:** Keep source code, configuration, migrations, and tests within this folder's scope.

## Cấp phát thuốc (`/staff/pharmacy`)

- Giao diện 2 cột (`PrescriptionQueue` + `PrescriptionDetail`):
  - Cột trái hỗ trợ chuyển nhanh giữa **`Chờ cấp phát`** (`scope=pending`) và **`Đã cấp phát`** (`scope=dispensed`) qua **PH-003**, lọc theo `Trạng thái giữ thuốc` (`COMMITTED`, `NOT_HELD`, `HELD`, `SETTLEMENT_LOCKED`, `EXPIRED`, `RELEASED`) và lọc nhanh theo tên người bệnh / 8 ký tự mã toa trên trang hiện tại.
  - Mỗi thẻ toa hiển thị số thứ tự (`001`, `002`…), **badge màu tiếng Việt** cho `latestHoldState`, tên người bệnh (tải lười qua `useQueuePatients` / `PT-004` theo vùng hiển thị) và tự làm mới nền mỗi 15 giây khi tab đang mở.
  - Ô `Tra cứu mã toa` vẫn nhận đủ 36 ký tự UUID để mở trực tiếp mọi toa (kể cả toa đã cấp).
  - Cột phải (`PrescriptionDetail`) tô màu trạng thái toa & từng dòng thuốc (`Đủ tồn` / `Thiếu tồn`), rút gọn mã toa/khoản thu dạng `#8-ký-tự` kèm mục mở rộng mã đầy đủ, giữ nguyên xác minh hồ sơ độc lập, đếm ngược 15 phút và xác nhận 2 bước trước khi cấp phát.

## Kho thuốc (`/staff/pharmacy/stock`)

- Hiển thị bảng tồn kho (`Tồn tổng`, `Đang giữ`, `Khả dụng`), badge màu trạng thái (`Hết hàng`, `Sắp hết`, `Còn hàng`), tổng số thuốc và `Trang X / Y`.
- Cho phép bấm **`Nhập thêm`** ngay trên từng dòng thuốc để mở khối nhập nhanh điền sẵn `medicineId` (giữ `Idempotency-Key` an toàn khi thử lại), đồng thời vẫn giữ tương thích đường dẫn `/staff/pharmacy/stock/adjust`.

Hồi quy tại `tests/pharmacy.test.tsx`, `tests/pharmacy-ux.test.tsx` và `tests/admin-queue-ux.test.tsx`.
