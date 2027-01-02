# Chạy AI local với Neon

## Web bản thử dùng FAQ nháp

SVM2 hiện dùng `quan-svm2-r4-20270101`. Cài gói portable bằng `python -m training.package_specialty install <duong-dan-zip>` trong `services/ai`, rồi đặt `AI_SPECIALTY_VERSION=quan-svm2-r4-20270101`. Gói ZIP này có SHA256 `13ec0f5d69e0deb39728251f53010732e26ea64a925a6995275537f668891f7d`. Runtime cần mã nguồn hỗ trợ hợp đồng r4 và các thư viện khớp manifest. Giữ gói cũ để có thể đổi cấu hình về bản trước. Hai cờ triệu chứng và nghiên cứu tiếp tục mặc định tắt.

Máy này pin `AI_INTENT_VERSION=hung-m3-web-preview-v1`, đã xác minh khớp registry, trọng số và phụ thuộc FAQ. Neon có thể active một gói của thành viên khác chưa cài trên máy. Pin chỉ chọn gói đã đăng ký cho máy này, không đổi active chung. Trước khi bỏ pin, cần cài đúng gói M3 đang active hoặc chọn phiên bản đã có bằng quy trình bàn giao của nhóm.

Theo yêu cầu bật Web để trải nghiệm trước khi bổ sung và duyệt nội dung, runtime có cờ `AI_FAQ_PREVIEW=true`, mặc định tắt. Chế độ này nạp riêng `drafts.json` và báo cáo hiệu chỉnh đã khớp checksum từ `artifacts/releases/faq/faq-web-draft-v1/`. Mỗi phản hồi FAQ có nhãn chưa được duyệt. Khi cần làm rõ, người dùng nhập lại câu hỏi được gợi ý. Bộ tra cứu không giữ lựa chọn giữa các phiên.

Lệnh sau chạy trong `services/ai` chuẩn bị gói riêng, đăng ký và kích hoạt M3 `hung-m3-web-preview-v1`, cấu hình SVM2 v3 và lưu cấu hình cũ tại `artifacts/web-preview.env.backup`. Tệp sao lưu có bí mật, luôn giữ ngoài Git. Bản thử giữ nguyên trạng thái DRAFT và lịch sử duyệt trên Neon. Không đọc tập 96 câu kiểm thử.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.enable_web_preview
```

Từ gốc repo, build rồi bật container AI.

```bash
services/ai/.venv/Scripts/python.exe tools/ai/run.py build
services/ai/.venv/Scripts/python.exe tools/ai/run.py up
```

Web local ở `http://127.0.0.1:15173`. Đăng nhập vai trò bệnh nhân để mở trợ lý. API đọc danh mục, giá và lịch từ Catalog, Appointment đang chạy. Tên cơ sở trên thẻ có hậu tố bản thử. Chọn lịch chuyển tới luồng đặt lịch của Web, chưa tự tạo đặt hẹn.

Đã nghiệm thu qua HTTP trên chính cổng Web ngày 01/01/2027. AI health trả READY, container healthy, đăng nhập bệnh nhân trả 200, tạo phiên trả 201. Các lượt liệt kê 9 khoa, tìm lịch khám mắt, hỏi giấy tờ và chọn lịch sau câu hỏi FAQ đều trả 200. Chọn lịch trả HANDOFF sau kiểm tra lại chỗ và giá. Không tạo đặt hẹn. Phản hồi đo khoảng 5–10 giây mỗi lượt. Bằng chứng cục bộ nằm trong `artifacts/web-preview-smoke.json`. Chưa kiểm tra tương tác bằng trình duyệt trong đợt này.

Các phần bên dưới mô tả quy trình phát hành nội dung chính thức. Khi nhóm duyệt xong, tạo gói FAQ chính thức, cấu hình cơ sở và phiên bản tương ứng, tắt `AI_FAQ_PREVIEW`, kích hoạt bản M3 khớp phụ thuộc rồi khởi động lại AI.

File riêng `services/ai/.env` chứa `DATABASE_URL` cho ứng dụng và `DATABASE_URL_UNPOOLED` cho migration. Trong Git Bash tại `services/ai`, chạy

```bash
./.venv/Scripts/python.exe -X utf8 -m app.local
```

Trình chạy nạp đúng file này, giữ ưu tiên các biến đã đặt trong shell và mở API ở `127.0.0.1:8010`. Lệnh uvicorn trực tiếp cần truyền `--env-file .env`.

## Docker Compose

Từ gốc repo, chạy

```bash
services/ai/.venv/Scripts/python.exe tools/ai/run.py check
```

Các lệnh `build`, `up`, `ps` và `logs` thao tác riêng service AI. Trình chạy dùng ba file môi trường của nhóm rồi nạp `services/ai/.env` sau cùng. URL AI được ưu tiên so với URL database khác từ file thành viên. Lệnh `up` cần image AI đã build và các dịch vụ nhóm đang chạy.

## Nhập FAQ nháp

Trong `services/ai`, chạy

```bash
./.venv/Scripts/python.exe -X utf8 -m training.import_faq_drafts
./.venv/Scripts/python.exe -X utf8 -m training.import_faq_drafts --apply
```

Chỉ đọc `drafts.json`. Không đọc tập hiệu chỉnh hay kiểm thử. Lần nhập lặp giữ nguyên nội dung đã có. Xung đột nội dung làm hoàn tác toàn bộ lần nhập.

Với các mục chưa có metadata, bản nháp dùng cơ sở `DRAFT_UNASSIGNED`, nhóm `unclassified_draft` và mốc ngày `1970-01-01T00:00:00Z`. Đây là các giá trị giữ chỗ vì schema bắt buộc có dữ liệu, cần thay bằng metadata được duyệt trước khi phát hành. Danh sách thiếu được lưu trong `artifacts/demo/faq/neon-draft-import.json`. Tệp nguồn giữ metadata gốc. Script luôn nhập `DRAFT`, không gán người duyệt hoặc thời điểm duyệt.

## Điều kiện sẵn sàng

Kết nối Neon thành công chưa đủ để `/ai/health` trả READY. Runtime còn cần mô hình đã đăng ký và kích hoạt, gói FAQ đã duyệt khớp phiên bản, cơ sở hợp lệ, và Identity, Catalog, Appointment đang sẵn sàng.

Cấu hình local đã chuẩn bị `rules-v1` và tên dự kiến `faq-reviewed-v1` cho gói FAQ sau khi duyệt. Đây là định danh phụ thuộc được đăng ký cùng mô hình, chưa xác nhận gói FAQ tồn tại hoặc đã được duyệt.

Bản demo `training.preview_chat` tiếp tục dùng dữ liệu mô phỏng. Không chuyển nội dung nháp thành APPROVED để vượt kiểm tra sẵn sàng.

## Trạng thái sau chuẩn bị

Neon có 48 phiên bản FAQ DRAFT, chưa có FAQ APPROVED. 32 mục thiếu cơ sở và ngày bắt đầu có giá trị giữ chỗ như mô tả ở trên. Nhập lại cùng nguồn cho kết quả 0 mục mới và 48 mục giữ nguyên.

Gói `hung-m3-team-v1-20261231` được đăng ký cùng dataset `intent-v1`, phụ thuộc `rules-v1`, `faq-reviewed-v1` và revision MiniLM hiện tại. Gói chưa được kích hoạt. Các tệp nằm trong `artifacts/releases/hung-m3-team-v1-20261231/`. Lần học team mới và bằng chứng API nằm trong `artifacts/team/`, với `measurements.json` và `tuned/selection.lock.json`.

Mỗi ứng viên được đo 200 lượt API sau 20 lượt làm nóng, dùng PostgreSQL tạm trên máy và HTTP giả lập. p95 của M1, M2, M3 lần lượt là 127,10 ms, 122,28 ms và 205,45 ms. Cả ba hoàn thành 100/100 hội thoại mô phỏng và không tạo thẻ sai. Các số này là kiểm thử phát triển cục bộ, chưa đo độ trễ Neon và các dịch vụ nhóm thật.

API hiện trả `503 AI_NOT_READY`. Cần hoàn tất metadata, duyệt nội dung và tạo gói FAQ trước khi cấu hình cơ sở, bật mô hình và nghiệm thu toàn luồng.

## Chuẩn bị triển khai với nội dung chính thức

Nhóm chọn chờ duyệt FAQ chính thức trước khi kích hoạt. Giữ nguyên 48 DRAFT trên Neon và bản đăng ký M3 chưa active cho tới lúc có bản xuất đã duyệt. Việc build image Docker có thể thực hiện trước, chưa đồng nghĩa chatbot đã READY.

- Rà [48 FAQ](../data/faq-review/faq_review.csv) và [60 nhãn hiệu chỉnh](../data/faq-review/validation_review.csv). Xác nhận nội dung, nguồn, mã cơ sở, hiệu lực và người duyệt. Điền theo [hướng dẫn](../data/faq-review/README.md).
- Dùng quy trình review, tạo gói và xuất bản trong [hướng dẫn FAQ](../app/retrieval/README.md). Tập 96 câu kiểm thử được giữ riêng, không dùng để chọn ngưỡng hoặc sửa nội dung.
- Khi có gói hợp lệ, đặt `AI_FACILITY_CODE`, `AI_FACILITY_NAME` theo cơ sở đã duyệt. Trong Compose, địa chỉ Identity, Catalog và Appointment dùng tên service cùng cổng nội bộ.
- Chỉ kích hoạt M3 khi mã FAQ, rules và encoder khớp bản đăng ký. Kiểm tra `/ai/health` trả READY trước khi nghiệm thu qua Web.

Gói chuyên khoa `quan-v3-20270101` được chuẩn bị cục bộ tại `artifacts/releases/specialty/quan-v3-20270101/` và cấu hình bằng `AI_SPECIALTY_VERSION`. Tính năng triệu chứng vẫn mặc định tắt.

## Hội thoại dùng chung với terminal

`app/dialogue/browsing.py` dùng chung thao tác tìm ngày gần nhất, xem thêm, xem lại và đổi buổi. API đọc dữ liệu qua Catalog, Appointment và lưu ngữ cảnh duyệt trong phiên PostgreSQL. Mỗi lượt tạo bộ duyệt riêng để tránh chia sẻ trạng thái giữa người dùng. Terminal dùng cùng mã điều phối với nguồn mô phỏng.

API tìm trong bảy ngày từ hôm nay khi người dùng chưa chọn ngày. Ngày cụ thể và điều kiện ngân sách được giữ nguyên, không tự nới để trả kết quả. Các chức năng duyệt chỉ đọc lịch. Bước chọn vẫn kiểm tra lại giá và chỗ trống trước khi chuyển sang đặt lịch.
