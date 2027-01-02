# Swagger API cả nhóm HQH Care

Một cổng tài liệu local cho chín service nghiệp vụ và AI, đọc trực tiếp các hợp đồng trong `contracts/http/` và `contracts/internal/`. Swagger UI được cài và phục vụ cục bộ, không dùng CDN, không nhúng tài khoản hoặc token.

## Chạy

Yêu cầu Node.js 24 trở lên. Từ thư mục này:

```powershell
npm ci --ignore-scripts
npm start
```

Mở <http://127.0.0.1:18080>. Web và backend vẫn chạy như trước tại <http://127.0.0.1:15173>. Mặc định công cụ chuyển tiếp các yêu cầu `/api/v1/` đến Gateway <http://127.0.0.1:8080>; vì cùng origin với Swagger nên Try it out không bị CORS giữa các cổng.

Có thể đổi cổng bằng `HQH_SWAGGER_PORT` và địa chỉ gateway bằng `HQH_SWAGGER_GATEWAY_URL`. Gateway phải là URL gốc loopback, không chứa tài khoản hoặc đường dẫn. Công cụ chỉ lắng nghe `127.0.0.1`.

## Phạm vi

| Phụ trách | Service                         |
| --------- | ------------------------------- |
| Huy       | Catalog, Clinical, Diagnostic   |
| Quân      | Patient, Appointment, Pharmacy  |
| Hưng      | Identity, Billing, Notification |
| Cả nhóm   | AI                              |

Có 90 thao tác công khai trong mười service. Năm mục bổ sung trình bày sáu thao tác nội bộ: AI health/models, adapter phục hồi của Identity/Billing/Diagnostic và Patient care-access. Các mục này chỉ đọc, không có Try it out, không được proxy qua cổng Swagger. GET danh sách khoản thu/chỉ định vẫn gọi được; POST phục hồi trên cùng đường dẫn bị chặn riêng theo phương thức.

Hợp đồng nguồn được giữ nguyên. Bản phục vụ Swagger đổi địa chỉ server cho các API công khai để gọi qua gateway và Việt hóa tiêu đề, tóm tắt, mô tả thao tác, tham số, phản hồi và các mô tả trường đã có. Ví dụ: IA_001 hiển thị **Tạo tài khoản bệnh nhân**. URL, tên trường JSON, mã lỗi, giá trị trạng thái và ràng buộc dữ liệu giữ nguyên để gọi đúng API. Các bản công khai/nội bộ được tách theo từng thao tác, giữ đủ `$ref`. Đây là tài liệu theo repo, không phải bằng chứng mọi endpoint đã được triển khai hoặc đang sẵn sàng. Bật AI riêng trước khi thử hội thoại.

Khi bổ sung API, cập nhật `vi-operations.json` cho tiêu đề/mô tả nghiệp vụ và `vi-text.json` cho đoạn mô tả nguồn tiếng Anh. Bộ kiểm thử sẽ báo nếu thiếu mô tả tiếng Việt hoặc việc dịch làm thay đổi cấu trúc API.

## Gọi API

1. Chọn Identity, dùng `POST /api/v1/auth/login` với tài khoản hợp lệ. `loginView` là `patient` hoặc `staff` (bao gồm bác sĩ).
2. Sao chép `data.accessToken`; chọn service cần thử, bấm **Authorize** và dán token, không thêm chữ `Bearer`. Token chỉ giữ trong trang hiện tại, không lưu vào localStorage. Sau đổi service/tải lại trang, Authorize lại.
3. API ghi yêu cầu `Idempotency-Key` dùng UUID riêng cho mỗi ý định. Nút tạo UUID chỉ tạo chuỗi để sao chép, không tự gửi yêu cầu. Khi kết quả thao tác chưa rõ, thử lại cùng UUID và body.
4. Các API yêu cầu lease: dùng cùng tài khoản gọi `GET /api/v1/auth/session?action=CL-010` (thay action theo API), lấy `data.authorizationLease` rồi nhập vào `X-Authorization-Lease` còn hạn.

Proxy giữ nguyên Authorization, lease, Idempotency-Key, body, HTTP status và correlation ID. Không tự đăng nhập, cấp quyền, ký bệnh án, thu tiền hay đánh dấu thành công. Gateway không chạy thì trả lỗi 502 rõ ràng. Khi ngừng dùng, Ctrl+C dừng riêng cổng Swagger.

## Kiểm tra

```powershell
npm test
```

Kiểm thử đối chiếu đủ 96 thao tác với hợp đồng nguồn, kiểm mô tả tiếng Việt và cấu trúc dữ liệu không đổi, `$ref`, phân tách API nội bộ theo phương thức, static asset, giới hạn địa chỉ upstream, bảo toàn request/response và phản hồi khi gateway không có. Proxy được thử với HTTP server giả trên loopback; không ghi lên database chung.
