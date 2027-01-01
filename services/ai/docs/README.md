# Tài liệu cuối kỳ · HQH Care AI

| Tài liệu                                                                        | Nội dung                                                                                |
| ------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| [Kết quả ứng viên SVM 2 v3](results/specialty-v3/) | Dữ liệu phát triển, kết quả train, kiểm thử và giới hạn trước khi bật |
| [Kế hoạch mở rộng SVM 2](SVM2_MO_RONG_README.md) | Phạm vi tên dịch vụ và triệu chứng, kiến trúc, dữ liệu, task, kiểm thử và điều kiện bật |
| [Thỏa thuận tích hợp chung](THONG_NHAT_TICH_HOP.md) | Hợp đồng giữa ba phần, hành vi khi có lỗi, dữ liệu và phiên bản phải khớp từ PR 6 |
| [Kiến trúc hệ thống (.docx)](HQH_Care_AI_Kien_truc.docx)                        | Luồng hội thoại, mô hình, 14 bảng PostgreSQL trên Neon, API, triển khai và khôi phục    |
| [Phân công lập trình và nghiệm thu (.docx)](HQH_Care_AI_Phan_cong_cuoi_ky.docx) | Chủ sở hữu từng tệp, dữ liệu chung, lịch 5 tuần, thứ tự tích hợp và tiêu chí bàn giao   |
| [Kết quả SVM 1 trên 144 câu kiểm tra](results/intent-v1/) | Lý do chọn M3, điểm M0–M3 trước và sau hỏi lại, trường hợp dễ nhầm và giới hạn dữ liệu |
| [Bàn giao phần Huy](HUY_AI.md) | Huấn luyện SVM 1, kiểm tra FastAPI, p95, RAM và đối chiếu M3 trước và sau tối ưu |
| [Kế hoạch phần việc của Hưng](HUNG_AI.md)                                       | MiniLM, FAQ, dữ liệu, xác thực, phản hồi, Envoy, giao diện chat và nghiệm thu           |
| [Bàn giao phần riêng của Hưng](HUNG_HANDOFF.md)                                 | Cách chạy, kết quả kiểm thử, dữ liệu chờ duyệt, điểm ghép nhóm và phiếu H3             |
| [So sánh truy xuất FAQ trên bản nháp](HUNG_FAQ_VALIDATION.md)                    | BM25, MiniLM và Hybrid trên 60 câu hiệu chỉnh, phân tích ca trả lời sai và hỏi lại      |
| [Thiết kế 3NF cho FAQ và phản hồi](HUNG_DB_3NF.md)                              | Khóa ứng viên, phụ thuộc hàm, ràng buộc và ca kiểm thử trên Neon test                  |
| [Cách chạy và đối chiếu encoder của Hưng](HUNG_ENCODER.md)                      | Chuẩn bị trọng số PyTorch CPU, gọi encode và so sánh vector tham chiếu                 |
| [Checklist nghiệm thu và phản biện](NGHIEM_THU.md)                              | Minh chứng cho từng kết luận, ca biên cần thử và các điểm cần thống nhất trước khi demo |

Hai bản Word giữ nguyên nội dung gốc, đối chiếu hệ thống tại `7f15558`. Các tên nhánh trong tài liệu phân công là đề xuất. Nhóm tích hợp qua PR vào `develop`.

## Luồng nghiệp vụ

```mermaid
flowchart TD
    Web["Web bệnh nhân"] --> Envoy --> Chat["FastAPI · Kiểm tra chủ phiên"]
    Chat --> Identity["Identity · Xác minh phiên"]
    Chat --> NLU["Ý định và điều kiện"]
    NLU --> DST["DST · Cập nhật điều kiện"]
    DST --> FSM{"FSM · Chọn hành động"}
    FSM -->|Hỏi chen| FAQ["FAQ đã duyệt"]
    FAQ -->|Tiếp tục tác vụ| FSM
    FSM -->|Tìm lịch| Read["Catalog và Appointment"]
    Read --> Filter["Lọc điều kiện bắt buộc"]
    Filter --> Rank["Xếp hạng và giải thích tối đa 3 lịch"]
    Rank --> Cards["Thẻ chưa giữ chỗ trên Web"]
    Cards -->|Người dùng chọn| Check["AI kiểm tra phiên, thẻ, giá và chỗ"]
    Check -->|Còn hợp lệ| Booking["Web đặt lịch · Bước 2"]
    Check -->|Thẻ cũ hoặc dữ liệu đổi| Refresh["Yêu cầu chọn lại"]
```

AI chỉ tra cứu qua API nghiệp vụ. [Web](../../../apps/web/src/features/chat/) xử lý chọn hồ sơ và giữ chỗ theo luồng sẵn có. Khi trợ lý gián đoạn, bệnh nhân vẫn có thể dùng bộ lọc thủ công.

## Mốc bàn giao

| Tuần         | Huy                                            | Quân                                                          | Hưng                                                                |
| ------------ | ---------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------- |
| 1 · Khung    | OpenAPI, mẫu thẻ, FastAPI, quy tắc gán 8 nhãn  | Nhãn khoa, phiên và kết quả mẫu của `run_turn`, migration 001 | Giao diện `encode`, vector và FAQ mẫu, ChatWidget, sự kiện chọn thẻ |
| 2 · Dữ liệu  | Khóa cách chia, chạy M1 và M2, tạo 003_models sau 001a | SVM 2 và từ điển, API phiên, kiểm tra gửi lại                 | MiniLM, BM25, Identity, migration 002_content sau 003_models và encoder dùng chung         |
| 3 · AI       | M3, nhận diện, DST, Catalog, lọc lịch          | FSM, Appointment, xếp hạng và xác nhận khoa                   | Đánh giá FAQ, lời giải thích, thẻ lịch và phản hồi                  |
| 4 · Tích hợp | Đóng gói V1, Compose, đo tài nguyên            | Gắn widget, mở bước 2, xử lý thẻ cũ và lỗi nguồn              | Envoy, phân quyền, giao diện và duyệt phản hồi                      |
| 5 · Đánh giá | So sánh V1/V2, lưu phiên bản và thử khôi phục  | Chạy 100 hội thoại, đối chiếu trạng thái và lỗi từng lượt     | Thử với người dùng, phân tích lỗi FAQ và kiểm tra quyền dùng mẫu    |

**Thứ tự ghép mã** — Huy bàn giao khung chung, Quân ghép phiên, Hưng ghép encoder và FAQ. Sau đó Huy ghép nhận diện, Quân ghép hội thoại, Hưng ghép giao diện, Quân kiểm tra toàn luồng. SVM 2 có PR riêng và mặc định tắt. Quân duyệt mã của Huy, Hưng duyệt mã của Quân, Huy duyệt mã của Hưng.

## Điểm bàn giao giữa ba người

- **Huy** giữ [hợp đồng API và mẫu](../../../contracts/http/ai-examples/), `app/schemas.py` và [Compose](../../../infra/compose/compose.yaml). Cung cấp kết quả nhận diện mẫu để hai người còn lại tích hợp sớm.
- **Quân** giữ thứ tự [migration](../alembic/versions/), `app/dialogue/manager.py`, [App.tsx](../../../apps/web/src/app/App.tsx) và [AvailableSlots.tsx](../../../apps/web/src/features/appointment/pages/AvailableSlots.tsx). Cung cấp trạng thái, hành động và danh sách lịch mẫu.
- **Hưng** giữ [encoder](../app/ml/), [Envoy](../../../envoy/envoy.yaml) và [giao diện chat](../../../apps/web/src/features/chat/). Cung cấp vector mẫu, kiểu `Handoff` và sự kiện chọn thẻ.

Dùng mẫu để ghép sớm. Khi nghiệm thu toàn luồng, ghi rõ dịch vụ nào đã gọi thật và dữ liệu nào vẫn mô phỏng.

[Phân bổ dữ liệu](../data/) · [Kế hoạch thực nghiệm](../training/) · [Kịch bản kiểm thử](../tests/) · [Tổng quan AI Service](../)


## Gói tương thích r4 — 01/01/2027

Xem [dữ liệu, xuất–nhập gói và rollback](MODEL_PACKAGING.md). r4 khóa tiền xử lý cùng mô hình và bổ sung ZIP chung M3/SVM 2/FAQ. Policy nghiên cứu là DRAFT, chưa kiểm định lâm sàng. AI_INTENT_VERSION chọn release đã đăng ký mà không đổi active chung. Số đo r3 giữ nguyên, r4 không train lại.
