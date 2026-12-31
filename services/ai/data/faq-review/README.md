# Rà soát 48 FAQ trước phát hành

Thư mục có hai bảng chờ duyệt. [faq_review.csv](faq_review.csv) chứa 48 câu trả lời. [validation_review.csv](validation_review.csv) chứa 60 câu hiệu chỉnh cùng nhãn hiện tại. Với bảng hiệu chỉnh, đối chiếu câu có một đáp án với `faq_id`, câu mơ hồ với tập mã `candidate_ids`, và câu ngoài phạm vi với `kind=out_of_scope`. Ghi quyết định và người rà soát sau khi kiểm tra. Cả hai bảng đều bắt đầu ở PENDING. Quy trình đóng gói yêu cầu FAQ và nhãn hiệu chỉnh đã được duyệt. Bộ 96 câu kiểm thử tiếp tục được giữ riêng.

Mở [faq_review.csv](faq_review.csv) bằng Excel hoặc trình soạn thảo. Bảng có 48 FAQ, mỗi mã xuất hiện một lần. File UTF-8 có BOM để Excel đọc tiếng Việt. Không chứa câu hiệu chỉnh hoặc câu kiểm thử.

Bảng sao chép nội dung bản nháp từ `artifacts/demo/faq/drafts.json`, SHA-256 `b1760c3519d3290771698314517e8cef8b2bac2b9e1178a519a4747892e50079`. Nội dung vẫn chờ duyệt. 32 mục thiếu cơ sở và ngày bắt đầu. 16 mục có tên cơ sở mô phỏng và ngày trong nguồn, chưa được xác nhận mã cơ sở.

## Cách điền

1. Đọc câu hỏi, đối chiếu câu trả lời với nguồn và sửa `proposed_answer` nếu cần. Xác nhận giả định mô phỏng trong nhóm.
2. Xác nhận `source_ref`. Nếu tài liệu đã đổi đường dẫn hoặc nội dung không còn đúng, cập nhật tham chiếu và ghi lý do vào `notes`.
3. Điền `facility_code` theo mã cơ sở thống nhất với cấu hình AI. `original_facility` giữ tên trong bản nháp để đối chiếu.
4. Xác nhận `valid_from` và `valid_to` theo ISO 8601 có múi giờ. Ngày bắt đầu là bắt buộc khi phát hành. Ngày kết thúc có thể trống nếu chưa quy định.
5. Ghi `APPROVED`, `NEEDS_CHANGES` hoặc `REJECTED` vào `decision` sau khi rà soát. Điền người duyệt và thời điểm ở `reviewer_name`, `reviewed_at`. Giữ `PENDING` nếu chưa có quyết định.

Các tên cột phục vụ rà soát trong nhóm. Trước khi xuất theo schema phát hành, cần đối chiếu người duyệt với UUID tài khoản. Chỉnh CSV không tự ghi Neon, tự kích hoạt M3 hoặc tự phát hành FAQ.

Giữ trống thông tin chưa xác nhận. Không lấy các giá trị giữ chỗ `DRAFT_UNASSIGNED` và `1970-01-01` trên Neon làm thông tin phát hành.

Sau khi duyệt, đối chiếu bảng với bản nháp hiện tại, tạo phiên bản FAQ kế tiếp theo quy trình phát hành, khóa cấu hình và kiểm tra gói. Chấm 96 câu giữ kín sau khi chốt, rồi kiểm tra API và Web theo tiêu chí nghiệm thu.

## Kiểm tra và xuất bằng công cụ

Trong Git Bash tại `services/ai`, kiểm tra những ô còn thiếu bằng lệnh sau.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.review_faq check
```

Công cụ đọc hai bảng CSV, 48 FAQ nháp và 60 câu hiệu chỉnh gốc. Không mở bộ kiểm thử, kết nối database hoặc đổi trạng thái duyệt. `ready=false` kèm mã dòng và tên trường cần bổ sung. Khi metadata đầy đủ, công cụ kiểm tra tiếp nhãn, nguồn và thời hạn để xác nhận có thể xuất.

Sau khi có quyết định duyệt thực tế, tạo JSON riêng ánh xạ đúng tên trong `reviewer_name` sang UUID tài khoản của người duyệt, ví dụ tại `artifacts/faq-reviewers.json`. Không dùng UUID ngẫu nhiên hoặc giả tên người duyệt. Khi có nhiều người, ánh xạ từng tên. Tên chưa có trong ánh xạ làm bước xuất dừng.

Lệnh xuất sau dùng thời điểm hiện tại để kiểm tra FAQ đang có hiệu lực. Có thể chỉ định `--at` theo ISO 8601 có múi giờ khi chuẩn bị bản áp dụng tại thời điểm khác.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.review_faq export \
  --reviewers artifacts/faq-reviewers.json \
  --version faq-reviewed-v1 \
  --output artifacts/reviewed/faq-reviewed-v1
```

Thư mục xuất chứa `source.json`, `validation.json` và `review.json`. Định danh phiên bản FAQ được tạo ổn định theo mã gói và mã FAQ. Dữ liệu có người duyệt, thời điểm duyệt và mã băm truy nguyên tới bản nháp, bảng rà soát và tập hiệu chỉnh gốc. Không ghi đè thư mục đã tồn tại. Nếu phải sửa bản đã xuất, dùng phiên bản mới.

## Đóng gói và đưa lên Neon

Dùng `training.release_faq build` với `source.json`, `validation.json` vừa xuất. `--version`, `--facility` và `--at` phải khớp `review.json`. Thư mục gói nằm dưới `artifacts/releases/faq/<version>`. Quy trình build so khớp chỉ mục đã lưu với kết quả hiệu chỉnh trước khi hoàn tất.

Khi gói đã tạo và kiểm tra xong, chạy kiểm tra xuất bản trước. Lệnh này đối chiếu mã băm của dữ liệu duyệt với gói và kiểm tra cấu hình truy xuất.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.publish_faq \
  --folder artifacts/releases/faq/faq-reviewed-v1 \
  --review artifacts/reviewed/faq-reviewed-v1
```

Thêm `--apply` để ghi Neon bằng `DATABASE_URL` trong cấu hình local. Mỗi FAQ được tạo thành phiên bản tiếp theo, giữ bản nháp và lịch sử cũ. Chạy lại cùng phiên bản không thêm trùng. Nếu nội dung của UUID đã xuất bản khác, hoặc thời hạn xung đột một phiên bản đã duyệt, toàn bộ giao dịch bị hoàn tác. Công cụ không thay mô hình active.

Kiểm thử xuất bản dùng 48 FAQ và 60 câu được sinh riêng trong fixture, cùng PostgreSQL tạm trên máy. Việc gán APPROVED cho các fixture không duyệt các bảng CSV thật.
