# Chạy AI local với Neon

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
