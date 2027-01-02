# Trợ lý HQH Care trên Android

Trợ lý dùng chung AI Service với Web qua Gateway, đăng nhập bằng tài khoản bệnh nhân. FAQ bản thử tiếp tục hiển thị nhãn chưa duyệt do backend trả về.

## Sử dụng

- Sau đăng nhập, chạm nút khuôn mặt trợ lý để mở cửa sổ chat nổi rộng gần bằng màn hình, chỉ chừa lề an toàn 8 dp mỗi bên. Nút ở nửa trên thì khung mở xuống dưới nút, nút ở nửa dưới thì khung mở lên phía trên. Đuôi ngắn nối vào cạnh trên hoặc dưới của khung. Kéo nút để thay đổi vị trí. Khi thả tay, nút chạy về góc gần nhất bằng animation 320 ms và ghi nhớ góc đó. Nút khởi đầu ở góc phải dưới, phía trên thanh điều hướng.
- Thu gọn để trở lại trang đang dùng. Hội thoại, vị trí nút và trang bên dưới vẫn được giữ trong phiên sử dụng.
- Khi đổi tab, nền chọn trong thanh menu trượt sang icon vừa bấm. Thanh vẫn chỉ có icon và giữ bo tròn hai đầu.
- Chat bung từ tâm nút trợ lý ở vị trí hiện tại và thu về đó khi đóng. Nút vẫn hiện trong lúc chat mở, đổi thành dấu đóng để bấm lần nữa. Nút Quay lại cũng dùng hiệu ứng thu về. Có thể kéo nút và mở/đóng tại cả bốn góc. Cửa sổ chỉ chiếm một phần màn hình, phần còn lại của ứng dụng vẫn thao tác được.
- Biểu tượng lịch sử mở danh sách tối đa 3 phiên, chọn từng phiên để xem và tiếp tục nếu phiên backend còn hiệu lực. Dấu cộng mở một đoạn chat riêng. Tạo phiên thứ tư sẽ bỏ phiên có thời điểm tạo cũ nhất khỏi lịch sử trên thiết bị.
- Mục “Xóa lịch sử trên máy” trong danh sách phiên xóa toàn bộ lịch sử trên thiết bị của tài khoản hiện tại sau khi xác nhận. Thao tác này không xóa dữ liệu trên server.
- Lịch sử và vị trí nút được lưu mã hóa trên thiết bị, tách theo tài khoản và địa chỉ Gateway. Nếu kho mã hóa không mở được, chat vẫn chạy và hiển thị thông báo chỉ lưu trong lần mở hiện tại.
- Lịch đã lưu sau khi mở lại app hoặc chuyển phiên chỉ để tham khảo. Tra lại lịch để chọn. Phiên hết hạn sẽ mở một đoạn chat mới riêng, nội dung cũ vẫn truy cập được qua lịch sử trong giới hạn 3 phiên.
- Trong lúc chờ phản hồi, chat hiển thị câu phù hợp với yêu cầu vừa gửi như “Đang tìm lịch khám…”, “Đang tra cứu chi phí…” hoặc “Đang kiểm tra lại lịch khám…”, kèm dấu chấm chuyển động. Nhãn được chọn từ nội dung yêu cầu và ngữ cảnh, backend hiện chưa cung cấp sự kiện tiến độ.
- Ô nhập dùng kiểu gọn, vùng bấm tối thiểu 48 dp, chữ 14 sp, tự giãn tối đa 3 dòng. Activity dùng `adjustResize` để tránh đẩy cả khung lên thanh trạng thái khi bàn phím xuất hiện.
- Chọn thẻ lịch để backend kiểm tra lại. Sau HANDOFF, bấm tiếp tục đặt khám và xác nhận chuyển trang. Màn hình đặt khám tải lại danh mục, giá và chỗ, ưu tiên đúng giờ đã chọn. Người dùng vẫn phải chọn hồ sơ và bấm giữ chỗ.
- Khi đang giữ chỗ, thanh toán hoặc xử lý yêu cầu tạo giữ chỗ, hoàn tất hoặc hủy bằng luồng hiện có trước khi chuyển lịch mới. Khi mở chat từ hộp thoại, thu gọn chat rồi đóng hộp thoại trước khi chuyển lịch.
- Trong màn chọn ngày và giờ khám, bấm tiêu đề tháng/năm để mở bảng 12 tháng. Có thể đổi năm bằng mũi tên hoặc nhập trực tiếp, rồi chọn tháng để nhảy đến đầu tháng; tháng hiện tại bắt đầu từ hôm nay. Nút “Hôm nay” đưa lịch về ngày hiện tại và các tháng đã qua bị vô hiệu hóa.
- Danh sách chọn người khám cuộn riêng, mở tại hồ sơ đang chọn. Hai nút “Đóng” và “Tạo hồ sơ mới” cố định ở cuối hộp thoại, nằm cùng hàng khi đủ chỗ và tự xuống hàng khi cỡ chữ hoặc chiều rộng yêu cầu.

## Chạy thử

Dùng JDK 17 và Android SDK 35. Gateway, Identity, Catalog, Appointment và AI Service cần đang chạy và có cấu hình model/FAQ hợp lệ.

Tại thư mục `apps/android`, dùng Git Bash để build APK và chạy unit test.

```bash
./gradlew.bat :app:testDebugUnitTest :app:assembleDebug -Pkotlin.compiler.execution.strategy=in-process --max-workers=2
```

APK nằm tại `app/build/outputs/apk/debug/app-debug.apk`.

Gateway mặc định trong source dùng `http://10.0.2.2:8080` cho emulator. Có thể cấu hình `gateway.url` trong `local.properties`. Nếu đang dùng `http://127.0.0.1:8080`, chạy lệnh sau với Android SDK Platform Tools để chuyển cổng thiết bị về máy phát triển.

```bash
adb reverse tcp:8080 tcp:8080
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## Kiểm tra giao diện

Kiểm tra nút trên bốn tab, đặt khám, hồ sơ, thông báo, chọn ngày, hủy/đổi lịch và Stripe WebView. Chỉ có một nút ở cửa sổ trên cùng. Thao tác cuộn và chạm ngoài nút vẫn hoạt động.

Mở bàn phím, thu gọn chat, xoay màn hình, đóng hẳn app rồi mở lại. Kiểm tra lịch sử và vị trí nút. Chuyển tài khoản để kiểm tra dữ liệu không bị dùng chung. Thử xóa lịch sử hoặc tạo hội thoại mới khi phản hồi đang chờ.

Tìm lịch, chọn giờ cuối rồi chuyển sang đặt khám để kiểm tra đúng slot. Thử lại khi giờ hết chỗ hoặc giá thay đổi. Kiểm tra rằng mở chat và chọn thẻ chưa tạo giữ chỗ. Khi đang thanh toán, kiểm tra thu gọn chat vẫn giữ trang Stripe và đồng hồ giao dịch tiếp tục chạy.

Unit test bao phủ hợp đồng JSON, retry giữ nguyên yêu cầu, phản hồi tới muộn, lịch cũ, vị trí nút, lỗi xung đột và kiểm tra slot/giá. Kiểm tra giao diện và kết nối backend thực tế cần emulator hoặc thiết bị.

## Kết quả kiểm tra khi tích hợp

Build APK debug bằng JDK 17 thành công. Toàn bộ 37 unit test Android, gồm 13 test chatbot và 3 test chọn tháng/tuần, đều qua. Các test kiểm tra tách phiên, giới hạn 3 phiên, khôi phục qua JSON, phiên hết hạn, chuyển phiên khi đang chờ phản hồi, hình học cửa sổ nổi theo mật độ điểm ảnh/vùng an toàn/bàn phím và chuyển tháng qua ranh giới năm. 48 test backend trong `test_handoff.py` và `test_selection_safety.py` đã qua ở đợt tích hợp trước.

APK cập nhật đã cài thành công lên CPH2531 bằng chế độ giữ dữ liệu. Đã kiểm tra trực tiếp mở/thu popup ở bốn góc, ô nhập khi có bàn phím, bấm nhanh mở/đóng liên tục và chuyển bốn tab. Đã đối chiếu ảnh giao diện trên điện thoại. Luồng đặt khám/thanh toán thực tế chưa kiểm thử trong đợt chỉnh UI này. Không tạo phiên chat, giữ chỗ hoặc giao dịch thanh toán để kiểm tra giao diện.

Đã kiểm tra trên CPH2531 danh sách hồ sơ cuộn hai chiều, hai nút cuối hộp thoại giữ nguyên vị trí và nằm cùng hàng. Bảng chọn tháng/năm hiển thị đủ 12 tháng, chuyển thành công sang tháng 2 năm kế tiếp và dùng “Hôm nay” để khôi phục ngày hiện tại. Các bước này không thay đổi người khám hoặc tạo đặt hẹn.
