# HQH Care · Seed cho buổi bảo vệ

Mỗi ca có một hồ sơ người thân độc lập dạng `DEMO <batch> <id>` thuộc cùng tài khoản bệnh nhân. Các lệnh dùng API của web, mặc định chạy tuần tự và ngừng khởi tạo ca mới khi một bước lỗi. Kịch bản `complete` đi qua cả xét nghiệm, nhận vé quay lại, ký kết luận, ký toa và cấp thuốc. Các ca khác dừng giữa quy trình để người trình bày thao tác tiếp.

**Chỉ ghi vào môi trường demo được phép.** Gateway chạy ở localhost vẫn có thể trỏ đến Atlas, Aiven hoặc RabbitMQ dùng chung. Kiểm tra cấu hình trước khi ghi. Script tạo lịch, thu và hoàn phí tại quầy, ký dữ liệu mô phỏng, giữ và xuất kho thật trong hệ thống được kết nối. Nó có thể phát sinh thông báo, nhật ký và thay đổi báo cáo. Dùng dữ liệu giả, ưu tiên tắt kênh gửi ra ngoài và dùng snapshot riêng trước khi chạy. Không có lệnh xóa hay hoàn tác hàng loạt.

## Chuẩn bị

- Chạy tại thư mục gốc với Node.js 24. Cờ `--experimental-transform-types` dùng để nạp các API TypeScript hiện có. Không cần cài thư viện mới.
- Cần Gateway, Identity, Patient, Catalog, Appointment, Billing, Clinical, Diagnostic, Pharmacy, Notification và các worker đồng bộ. Gateway mặc định ở `127.0.0.1:8080`. Nếu web proxy API, có thể thêm `--port 5173` hoặc `--port 15173`.
- Dùng tài khoản đang hoạt động trong `services/identity/.env.demo-passwords.json`. Giữ tệp này ngoài Git. Script không tự cấp quyền, tạo người dùng, thay đổi danh mục giá hoặc đặt lại mật khẩu.
- BS. Minh cần có liên kết Catalog, dịch vụ khám đã định giá và dữ liệu đồng bộ qua các dịch vụ. Chọn dịch vụ bằng `--service <UUID>` nếu không muốn dùng dịch vụ hợp lệ đầu tiên. Mặc định dùng `--test LAB-01 --medicine MED-114`. Đổi mã trước khi tạo đợt nếu cần. Nội dung toa và xét nghiệm chỉ dùng minh họa phần mềm.

| Tab | Tài khoản | Thao tác |
|---|---|---|
| 1 · Bệnh nhân | 0321959836 | Chọn hồ sơ DEMO tương ứng để xem lịch, biên nhận và bệnh án |
| 2 · Bác sĩ | 0966372401 | Mở bàn khám, đọc kết quả và ký |
| 3 · Nhân viên | 0909999904 | Chuyển khu vực tiếp nhận, thu ngân, xét nghiệm, dược hoặc quản trị |
| 3 · Người duyệt | 0839271370 | Đăng xuất riêng tab 3 rồi đăng nhập để duyệt kết quả người khác đã nhập |

## Chạy trên PowerShell

```powershell
# Chỉ in danh sách kịch bản, không kết nối
node --experimental-transform-types tools/defense/seed.mjs

# Kiểm tra đăng nhập, quyền, danh mục, kho và ca. Có tạo phiên và nhật ký đăng nhập.
node --experimental-transform-types tools/defense/seed.mjs --check --create-shifts --receive-stock

# Chạy thử một ca hoàn chỉnh trên DB demo riêng
node --experimental-transform-types tools/defense/seed.mjs --apply --demo-db --create-shifts --receive-stock --only complete --batch thu-01
node --experimental-transform-types tools/defense/seed.mjs --verify --batch thu-01

# Đợt bảo vệ đầy đủ. Mã đợt mặc định là ngày hiện tại theo giờ Việt Nam.
node --experimental-transform-types tools/defense/seed.mjs --apply --demo-db --create-shifts --receive-stock
node --experimental-transform-types tools/defense/seed.mjs --verify
node --experimental-transform-types tools/defense/seed.mjs --report
```

- Mở `.runtime/defense/<batch>.md` để tra tên hồ sơ, mã và liên kết. Lệnh `--report` cũng tạo bảng tra cứu `.html` cạnh file Markdown. Tìm theo tên hoặc vai trò và bấm nút để sao chép mã hoặc địa chỉ sang tab tương ứng. Đường dẫn xét nghiệm mở danh sách, tìm theo 8 ký tự đầu của mã XN. Mã LAB trên mẫu là mã vạch.
- `--create-shifts` chỉ bổ sung ca khi thiếu chỗ. Ca 30 phút chia 3 khung 10 phút, tìm khoảng trống của bác sĩ và phòng DEMO. Kiểm tra lịch hôm nay cho check-in, ngày mai cho đổi và hủy do giới hạn 2 tiếng. `--receive-stock` cho phép thêm lô thuốc demo nếu thiếu hàng. Bỏ cả hai cờ để chỉ dùng ca và kho sẵn có.
- Để chỉ chuẩn bị vài màn hình, thêm `--only waiting,review,published,returned,draft,paidDrug`. Mỗi ID có lịch và bộ chứng từ riêng. Dùng `--batch` chữ thường, số, gạch nối, tối đa 30 ký tự. Dùng cùng mã đợt trong lệnh kiểm tra.
- Nên chạy thử trước, sau đó chạy đợt cho buổi bảo vệ vào đúng ngày. Giữ chỗ và lịch chờ thu có hạn 10 phút, giữ thuốc cũng có hạn. Chuẩn bị lại riêng các ca ngắn hạn sát giờ bằng một mã mới, ví dụ `--batch live-02 --only drugFee,unpaid,held`. Lệnh verify đối chiếu trạng thái chính, riêng held chỉ kiểm tra hạn lưu. Với ca complete, lệnh còn kiểm tra bệnh án, toa, kết quả công bố và ba biên nhận từ tài khoản bệnh nhân.

## Chạy trên hệ thống demo dùng chung

Chỉ dùng sau khi nhóm đã cho phép ghi dữ liệu dùng chung. Đổi cờ `--demo-db` thành `--shared-demo`. Hai cờ này xác nhận môi trường bạn định dùng, không chuyển cấu hình database. Địa chỉ web trong bảng tra cứu là `http://127.0.0.1:15173` cho bản Docker dùng chung hoặc `http://127.0.0.1:5173` cho bản phát triển. Trên hệ thống chung, script ưu tiên tạo ca cách hiện tại ít nhất 3 giờ 30 phút nếu còn đủ thời gian trong ngày.

```powershell
node --experimental-transform-types tools/defense/seed.mjs --apply --shared-demo --create-shifts --receive-stock --jobs 4
node --experimental-transform-types tools/defense/seed.mjs --verify --jobs 4
node --experimental-transform-types tools/defense/seed.mjs --report
```

Với `--jobs 4`, script chạy ca complete trước, sau đó tối đa bốn ca song song. Nếu gặp lỗi, các ca đang chạy tiếp tục đến điểm dừng. Đợi lệnh kết thúc rồi chạy lại. Mỗi ca có khóa riêng. Khi có phiên bản lịch mới, script chỉ thử lại nếu bệnh nhân, lịch, khoản thu, khung giờ và trạng thái vẫn đúng.

## Chọn điểm bắt đầu

| Màn hình | ID và việc có thể làm ngay |
|---|---|
| Hồ sơ và đặt lịch | `profile` chọn giờ và thanh toán, `held` minh họa chỗ đang giữ ở backend, `unpaid` thu phí khám |
| Quản lý lịch | `confirmed` check-in, `moved` xem lịch đã đổi, `cancelled` xem hủy trước khi trả |
| Thu ngân | `refund` chờ hoàn, `refunded` đã hoàn, `labFee` chờ thu xét nghiệm, `drugFee` chờ thu tiền thuốc |
| Tiếp nhận và bác sĩ | `waiting` chờ nhận, `absent` vắng, `exam` bắt đầu nhập bệnh án, `note` đã lưu chẩn đoán, `noRx` đã ký không kê thuốc |
| Phòng xét nghiệm | `labPaid` chờ lấy mẫu, `labCancelled` bác sĩ đã hủy, `specimen` chờ nhập, `rejected` chờ lấy lại, `recollected` đã lấy lại |
| Duyệt kết quả | `result` nháp, `review` chờ duyệt độc lập, `rework` cần chỉnh sửa |
| Quay lại sau xét nghiệm | `published` vào Chờ nhận để nhận lại vé, `returned` đã nhận lại và có thể kê toa |
| Ký và cấp thuốc | `draft` ký kết luận, `signed` ký toa, `prescription` giữ thuốc, `released` giữ lại sau giải phóng, `paidDrug` cấp thuốc |
| Tổng kết | `complete` xem bệnh án, kết quả, biên nhận và thuốc đã cấp. Xem thêm thông báo và báo cáo ngày sau khi worker xử lý |

### Giới hạn và phục hồi

- Để trình diễn Stripe Sandbox, dùng hồ sơ `profile`, chọn giờ trống và giữ chỗ ngay trong tab 1. Trang xác nhận cần dữ liệu điều hướng của trình duyệt. Script không tạo giao dịch Stripe, không sử dụng thẻ và không gọi số tiếp vì có thể gọi nhầm người khác trong hàng chờ. Đăng ký, OTP, quản lý tài khoản, thay đổi danh mục và AI không được tự động hóa. Thông báo và báo cáo phát sinh theo các sự kiện của hệ thống.
- Giữ nguyên `.runtime/defense/<batch>.json` trên cùng máy với cùng môi trường. Đừng dùng lại một mã cho hai DB. File ghi các bước đã thành công, không chứa mật khẩu hay token. Nếu worker chậm hoặc không thể làm mới phiên, kiểm tra dịch vụ rồi chạy lại cùng lệnh. Bước ghi dùng khóa chống trùng ổn định theo đợt, ca và thao tác. Nếu bị ngắt đột ngột, chỉ gỡ file .lock của đợt sau khi chắc chắn tiến trình tương ứng đã dừng.
- Khi ca đã được thao tác tiếp hoặc hết hạn, chạy lại cùng đợt sẽ bỏ qua ca đã xong. Dùng đợt mới với `--only` để tạo ca thay thế. Không xóa nhật ký để ép chạy lại. Nếu lỗi sau khi thu, đối chiếu khoản thu và biên nhận trước khi tạo đợt khác. Khi khôi phục snapshot DB, dùng mã đợt mới.
- Chạy kiểm thử mô phỏng ngoại tuyến bằng `node --test --test-isolation=none tools/defense/seed.test.mjs`. Các test này không thay thế lần chạy thử với DB và worker.
