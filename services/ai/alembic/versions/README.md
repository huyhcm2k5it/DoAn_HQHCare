# Lược đồ PostgreSQL của AI Service

Chuỗi Alembic có một đầu cuối `001 → 001a → 003_models → 002_content`. Khi nâng đến `002_content`, lược đồ có 14 bảng nghiệp vụ, chưa tính `alembic_version`.

1. Quân · `001_chat.py` tạo `chat_sessions`, `chat_session_slots`, `chat_messages` và `chat_suggestions`.
2. Quân · `001a_dialogue.py` thêm cột JSONB `dialogue_context` vào `chat_session_slots`. Hạ về `001` sẽ mất dữ liệu trong cột này.
3. Huy · `003_models.py` tạo `dataset_versions`, `dataset_samples`, `model_versions`, `model_parameters` và `model_metrics`. Các khóa ngoại chỉ tham chiếu bảng của nhóm này.

4. Hưng · [002_content.py](002_content.py) tạo `faq_entries`, `faq_versions`, `faq_variants`, `chat_feedback` và `feedback_reviews`. Alembic đi theo `down_revision = "003_models"`. Xem [thiết kế 3NF](../../docs/HUNG_DB_3NF.md) để đối chiếu khóa và phụ thuộc hàm.

## Phạm vi của 002_content

Migration chỉ tạo lược đồ, không nhập dữ liệu nháp. Nếu chưa cài `btree_gist`, lệnh nâng phiên bản tạo tiện ích trong schema `public` của database đích để tránh phụ thuộc vào schema thử tạm thời. Kiểm tra quyền tạo tiện ích, quyền trên schema và mức độ tin cậy của schema trước khi chạy. Nếu đã cài, migration dùng lại tiện ích. Hạ về `003_models` xóa dữ liệu của năm bảng mới, giữ nguyên chín bảng cũ và không gỡ tiện ích dùng chung.

Ràng buộc loại trừ ngăn hai bản `APPROVED` cùng FAQ và cơ sở có thời gian giao nhau. Việc đóng bản cũ, kiểm tra quyền của chủ tin, ghi lịch sử theo thứ tự và lọc mẫu trước khi xuất thuộc luồng nghiệp vụ ở các bước sau.

## Kiểm thử phần nội dung

Từ `services/ai`, chạy bằng Git Bash trong môi trường của Hưng.

```bash
./.venv/Scripts/python.exe -m alembic heads
./.venv/Scripts/python.exe -m alembic history
./.venv/Scripts/python.exe -m pytest tests/test_content_migration.py -q -rs
```

Ca đầu kiểm tra chuỗi và SQL do Alembic sinh mà không cần kết nối. Các ca tích hợp của Hưng chỉ dùng `AI_TEST_DATABASE_URL` trong môi trường tiến trình, trỏ tới **Neon test riêng** qua TLS, hostname trực tiếp kết thúc bằng `.neon.tech`. Không dùng URL ứng dụng hay endpoint có `-pooler`. Tên miền chỉ nhận diện nhà cung cấp, cần kiểm tra đúng nhánh thử trước khi đặt biến. Mỗi ca dùng schema riêng do `isolated_db` tạo và dọn. Các ca bị bỏ qua chưa xác nhận ràng buộc trên PostgreSQL.

## Kiểm thử

Từ `services/ai/`, dùng `python -m alembic heads` và `python -m alembic history` để kiểm tra chuỗi. Đặt `AI_TEST_DATABASE_URL` cho PostgreSQL thử để chạy `python -m pytest tests/test_migration.py -q`. Mỗi ca dùng một schema riêng. Kiểm tra cả nâng lên head, hạ về 001a và giữ dữ liệu chat.

Từ `services/ai/`, chạy `python -m pytest tests/test_models_migration.py -q` để thử riêng trên SQLite trong bộ nhớ. CI đặt `AI_TEST_POSTGRES_URL` trỏ tới PostgreSQL 18 tạm, chỉ dùng cơ sở dữ liệu `hqh_ai_test` trên 127.0.0.1. Mỗi bài thử tạo và dọn lược đồ riêng. Kiểm tra cả hai chiều, giữ bảng có sẵn, ngăn hai mô hình cùng hoạt động và từ chối khóa ngoại sai.

Chỉ thử hạ phiên bản trên cơ sở dữ liệu dùng cho kiểm thử. Hạ từ `003_models` về `001a` xóa năm bảng mô hình và dữ liệu trong đó. Khi chỉ cần quay về mô hình trước, dùng lệnh chọn phiên bản ở [registry](../../app/ml/).
