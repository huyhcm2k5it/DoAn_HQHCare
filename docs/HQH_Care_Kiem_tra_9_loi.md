# Kiểm tra lại 9 lỗi nghiệp vụ

Dùng dữ liệu thử tách biệt cho các bước ghi. Chạy cùng phiên bản Web, Appointment, Patient và Pharmacy. Mở phiên trình duyệt riêng cho từng vai trò.

## Kiểm tra cấu hình trước khi chạy

- **01 · Dược sĩ**. Patient cần CARE_PHARMACY_BASE_URL trỏ tới Pharmacy trong mạng nội bộ. Với tài khoản chỉ có PHARMACY, kiểm tra GET /api/v1/patients/{patientId} trên hồ sơ có toa đã chốt và quyền bệnh nhân còn hiệu lực. Nếu trả 403, đối chiếu trạng thái, tokenVersion và quyền trong bản sao Identity của cả hai dịch vụ. Nếu trả 503, kiểm tra kết nối nội bộ và nhật ký theo mã yêu cầu. Không cấp thêm RECEPTION.
- **08 · Bác sĩ**. Đối chiếu ID người dùng DOCTOR đang ACTIVE trong Identity với identity_user_id của bác sĩ ACTIVE trong Catalog. Lần kiểm tra bộ demo này có 13/14 liên kết. Tài khoản đuôi 0911 chưa có bản ghi tương ứng. Không dùng tài khoản đó để trình diễn cho đến khi người phụ trách xác nhận đúng bác sĩ và ca khám. Nếu đổi liên kết đã có, đối chiếu chủ cũ và chủ mới trước khi sử dụng công cụ services/catalog/cmd/rebind-doctor. Nếu là bác sĩ mới, tạo hồ sơ đúng chuyên khoa theo quy trình quản trị. Sau khi CatalogChanged đồng bộ, đăng nhập lại và thử cả ca được phân công lẫn ca của người khác.

## Hai ca nghiệm thu

1. Đặt lịch có phòng, đổi sang ca ở phòng khác. Đối chiếu phòng ở lịch sử, chi tiết và hàng đợi tiếp nhận. Thử thêm ca chưa có phòng (04). Chọn tại quầy rồi chuyển sang Stripe và trở lại. Kiểm tra hướng dẫn, số tiền đã thu từ Billing và nhãn khi chưa phát sinh hoàn tiền (07).
2. Chọn vé FIRST trước khi gọi số. Sau khi gọi, nếu gặp 409 thì xem lại vé rồi xác nhận một lần. Làm tương tự với RETURN và thử vé biến mất khỏi hàng chờ (02). Nhập bản 01, trả làm lại, sửa thành 02, gửi duyệt. Mô phỏng 503 khi mở hộp thoại duyệt, kiểm tra nút xác nhận bị khóa, bản nháp còn nguyên và có thể tải lại. Công bố bằng người duyệt khác, đối chiếu bản 02 ở phía bác sĩ và bệnh nhân (05). Thu tiền thuốc, kiểm tra dược sĩ xem được đúng hồ sơ, bị từ chối ngoài phạm vi và không tạo lần cấp thứ hai khi bấm lại (01).

Ở cả hai ca, thử bộ lọc thu và hoàn với 0, 1 và nhiều dòng (03). Nhập sai định dạng, thiếu, đủ rồi dư tiền, kiểm tra cảnh báo và tiền thừa (06). Tìm cùng mã hai lần, đối chiếu tiêu đề và nút xác nhận sau mỗi lần tải (09).

Không lưu mật khẩu, token hoặc thông tin bệnh nhân vào báo cáo kiểm thử.
