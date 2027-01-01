# HQH Care AI · Trợ lý tìm lịch khám

**Thử chatbot trên terminal** · Xem [cách chuẩn bị máy và chạy M3 của nhóm](app/retrieval/README.md#team-preview). Bản thử dùng lịch mô phỏng và FAQ nháp, không cần kết nối Neon.

Xem [cách chạy local với Neon và nhập FAQ nháp](docs/LOCAL_NEON.md). Trình chạy local và Compose dùng file riêng của AI.

**SVM 1 đã chọn M3** · Trên [144 câu kiểm tra v1](docs/results/intent-v1/), MiniLM + LinearSVC dự đoán trực tiếp đúng 125 câu (Macro-F1 86,75%). Khi áp dụng ngưỡng hỏi lại, M3 trả lời đúng 113 câu, sai 8 và hỏi lại 23. Macro-F1 còn **84,33%**, thấp hơn mục tiêu 85%.

**Cấu hình dùng chung** · Khi ghép AI bằng Docker Compose, cả nhóm sửa `pose.env` Huy đã gửi. Xem [vị trí tệp, các biến cần đặt và cách nạp](#docker-ai).

**Dữ liệu ý định v1** · [960 câu của ba phần, danh sách chia tập và số đo M0–M3](data/intents/v1/). Huy đã duyệt bản tổng hợp v1 cho SVM 1. Dùng `python -m training.intent_v1 --team` để khôi phục đúng bản chia.

Đồ án môn Phát triển các hệ thống thông minh. Nhóm xây dựng trợ lý tiếng Việt cho bệnh nhân đã đăng nhập trên Web HQH Care. Thư mục này mô tả thiết kế và kế hoạch thực nghiệm. Các ngưỡng đánh giá là mục tiêu dự kiến.

**Tài liệu cuối kỳ** · [Kiến trúc và phân công](docs/) · [Chia dữ liệu](data/) · [Thực nghiệm](training/) · [Kiểm thử](tests/) · [Checklist bảo vệ](docs/NGHIEM_THU.md)

**Bắt đầu** · [Thỏa thuận tích hợp giữa Huy, Quân và Hưng](docs/THONG_NHAT_TICH_HOP.md) · [Phiên, tìm lịch và demo của Quân](docs/QUAN_AI.md) · [Lộ trình của Huy](#lo-trinh-huy) · [Chạy FastAPI trên máy cá nhân](#chay-fastapi)

## Phân công

| Thành viên         | Phần AI và kết quả bàn giao                                                                                                      | Tích hợp                                                                |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Hoàng Phú Huy      | SVM 1 nhận diện 8 ý định, trích điều kiện, cập nhật trạng thái (DST), lọc lịch. So sánh M1–M3 với bộ luật M0.                    | FastAPI, OpenAPI, Catalog, quản lý mô hình, Docker Compose              |
| Nguyễn Gia Quân    | SVM 2 gợi ý chuyên khoa, điều phối hội thoại (FSM), tìm và xếp hạng lịch. So sánh với từ điển và tổng hợp kết quả 100 hội thoại. | Phiên trên Neon, Appointment, gắn widget và chuyển sang bước 2 đặt lịch |
| Võ Nguyễn Bảo Hưng | Bộ mã hóa MiniLM dùng chung, truy xuất FAQ, giải thích gợi ý. So sánh BM25 với MiniLM và tổ chức thử nghiệm người dùng.          | Identity, Envoy, giao diện chat, phản hồi và quyền sử dụng mẫu          |

Cả ba cùng viết dữ liệu. Mỗi người soạn **320 câu ý định**, 16 FAQ có nguồn và 32 câu hỏi đánh giá FAQ. Xem [bảng phân bổ](data/) cho dữ liệu chuyên khoa, hội thoại và quy trình rà soát chéo.

## Luồng tìm lịch

1. [Web](../../apps/web/src/features/chat/) gửi tin qua Envoy. [AI Service](app/) xác minh tài khoản với Identity và kiểm tra chủ phiên.
2. Trợ lý nhận diện ý định, cập nhật điều kiện và hỏi lại khi còn thiếu thông tin. Nếu người dùng hỏi chen về thủ tục, trợ lý trả lời từ FAQ đã duyệt rồi tiếp tục tác vụ đang dở.
3. Catalog cung cấp danh mục và giá. Appointment cung cấp giờ trống. Trợ lý lọc điều kiện bắt buộc trước khi xếp hạng, rồi trả tối đa ba thẻ **Chưa giữ chỗ** kèm lý do.
4. Khi người dùng chọn thẻ, dịch vụ kiểm tra lại phiên, giá và chỗ trống. Web mở bước 2 để người dùng tiếp tục đặt lịch. Nếu trợ lý gián đoạn, người dùng vẫn có thể tìm lịch thủ công.

Ví dụ, “sau 17 giờ, dưới 300 nghìn” loại cả lịch lúc 17:00 và lịch giá 300.000 đồng. “Bỏ giới hạn phí” chỉ xóa ràng buộc về phí. Các thẻ cũ hết hiệu lực.

## Giới hạn

[SVM 2 v2](docs/QUAN_AI.md#svm-2) hỗ trợ 9 khoa và mặc định tắt. Xem [cách huấn luyện và bật thử](training/README.md#svm2). Khi được bật, mô hình chỉ gợi ý khoa từ tên dịch vụ và chờ người dùng xác nhận. Trợ lý không suy khoa từ triệu chứng, chẩn đoán, kê đơn, giữ chỗ hay tự tạo, đổi hoặc hủy lịch.

Xem thêm [các mô-đun FastAPI](app/), [lược đồ PostgreSQL trên Neon](alembic/versions/) và [giao tiếp giữa Web và AI Service](../../contracts/http/ai-examples/).

<a id="lo-trinh-huy"></a>

## Lộ trình của Huy

24 commit dưới đây dành cho phần lập trình của Huy, sau [PR tài liệu #73](https://github.com/huyhcm2k5it/DoAn_PTPMHDV_Nhom5_PTITHCM/pull/73). Các số PR 1–5 là thứ tự trong kế hoạch cá nhân. Mỗi PR đi từ `huy_ai` vào `develop`. Xem [kế hoạch chung](docs/) để phối hợp thứ tự ghép mã với Quân và Hưng.

Mỗi ô đã đánh dấu biểu thị phần việc được triển khai và kiểm tra trên nhánh. Khi mở PR, ghi rõ lệnh đã chạy, kết quả, phần còn mô phỏng và thay đổi mà thành viên khác cần biết.

### PR 1 · Tuần 1 · Khung FastAPI và hợp đồng dùng chung

- [x] 01 · Khởi tạo FastAPI, cấu hình và môi trường Python riêng.
- [x] 02 · Đặc tả OpenAPI cho 3 API của bệnh nhân và 2 API nội bộ.
- [x] 03 · Chốt schema Pydantic cho 8 ý định, điều kiện, thẻ, lỗi và phản hồi.
- [x] 04 · Kiểm tra trạng thái phục vụ và cung cấp mẫu tích hợp cho Web.
- [x] 05 · Kiểm thử hợp đồng, dữ liệu mẫu, ca sai và trạng thái thiếu mô hình.

**Bàn giao** — Quân thử phiên, gửi lại tin và chọn thẻ. Hưng thử giao diện, lỗi và quyền dùng phản hồi. Phân biệt API đã đặc tả với API đã chạy được.

### PR 2 · Tuần 2 · Dataset và mô hình đối chứng

**Trạng thái dữ liệu** — [Bản chốt ý định v1](data/intents/v1/) gồm 320 câu mỗi phần, giữ nguồn AI. Bản demo trước đây dùng 640 câu bổ sung riêng. Kết quả từ hai bộ phải báo cáo riêng.

- [x] 06 · Chốt hướng dẫn gán nhãn, chuẩn bị phần dữ liệu Huy theo [bảng phân bổ](data/).
- [x] 07 · Chốt 960 câu ý định, 265 họ câu và [xác nhận của Huy](data/intents/v1/approval.json).
- [x] 08 · Tách theo họ câu, lưu mã chia tập để chạy lại. Mục tiêu 672 / 144 / 144.
- [x] 09 · Xây M0 bằng bộ luật từ khóa, ghi riêng trường hợp không khớp.
- [x] 10 · Huấn luyện M1 với TF-IDF từ và MultinomialNB.
- [x] 11 · Huấn luyện M2 với TF-IDF từ, ký tự và LinearSVC.

**Bàn giao** — Chứng minh các họ câu không giao nhau, chỉ học TF-IDF trên tập huấn luyện và lưu kết quả hiệu chỉnh. Giữ kín tập kiểm tra.

### PR 3 · Tuần 3 · M3, đánh giá và suy luận

- [x] 12 · Nối M3 với `encode(texts)`, kiểm tra vector 384 chiều và chỉ huấn luyện LinearSVC. Đã chạy với trọng số MiniLM thật. Kiểm tra revision và độ dài sau khi bổ sung ngữ cảnh.
- [x] 13 · Tính Accuracy, Precision, Recall, Macro-F1 và ma trận nhầm lẫn.
- [x] 14 · Tạo biểu đồ, ma trận, đo thời gian và RAM trên cùng CPU cho M0–M3 bằng `training.benchmark`.
- [x] 15 · Thử tham số, ngưỡng hỏi lại và viết bước khóa cấu hình. Đã khóa M3 trên bản v1 sau khi đo FastAPI cục bộ cho ba ứng viên.
- [x] 16 · Bàn giao [`predict_intent` và cờ hỏi lại](app/nlu/) để Quân ghép vào FSM.

[M3 trên bộ v1](training/#m3-trên-bộ-ý-định-v1) đúng 124/144 câu hiệu chỉnh trước hỏi lại. Macro-F1 đạt 0,8629 trước và 0,8734 sau hỏi lại. Xem [bàn giao và giới hạn đo của Huy](docs/HUY_AI.md). Đã chấm [144 câu kiểm tra](docs/results/intent-v1/) sau khi khóa mô hình và ngưỡng.

**Bàn giao** — Giải thích lựa chọn bằng [kết quả đo](training/), phân tích lỗi gõ và câu mới. Điểm quyết định của LinearSVC không phải xác suất.

### PR 4 · Tuần 3–4 · Hội thoại và nghiệp vụ

- [x] 17 · Trích khoa, ngày, giờ, mức phí và ưu tiên từ câu tiếng Việt.
- [x] 18 · Cập nhật DST, giữ điều kiện khi hỏi chen và xóa đúng trường khi đổi ý.
- [x] 19 · Kết nối Catalog CA-001–003, xử lý phân trang, thiếu giá và lỗi nguồn.
- [x] 20 · Lọc lịch theo điều kiện bắt buộc trước khi chuyển Quân xếp hạng.

**Bàn giao cho Quân** — Xem [cách ghép từng lượt](app/dialogue/), [đọc Catalog](app/clients/), [lọc trước xếp hạng](app/reco/) và [phát lại 9 lượt mô phỏng](tests/#pr-4). PR 4 dùng ý định đã gán sẵn và phản hồi HTTP mô phỏng đối chiếu OpenAPI. Cần ghép FSM, AP-004, xếp hạng và kiểm tra thẻ trên hệ thống thật.

### PR 5 · Tuần 4–5 · Triển khai và nghiệm thu

- [x] 21 · Viết [migration 003](alembic/versions/) cho 5 bảng và thử nâng cấp, hoàn tác độc lập. Bản 003_models nối sau 001a. Đã kiểm tra `ai_db` trên Neon ở `002_content` với 14 bảng nghiệp vụ.
- [x] 22 · Đăng ký và khôi phục [phiên bản mô hình](app/ml/), kiểm tra quyền [API quản trị](app/api/). Chờ bộ xác thực Identity thật.
- [x] 23 · Đóng gói Docker, ghép [profile Compose](#docker-ai) và kiểm tra trang đặt lịch thủ công riêng. Còn chờ kiểm tra toàn luồng từ widget với các dịch vụ thật.
- [ ] 24 · Đã [đo FastAPI và so sánh hai bản M3 trên 100 ca hồi quy](docs/HUY_AI.md). Còn chờ nhóm chạy [V1/V2 trên 100 hội thoại độc lập](docs/NGHIEM_THU.md#so-sanh-v1-v2), đối chiếu số liệu và hoàn thiện báo cáo.

**Bàn giao** — Đối chiếu [checklist bảo vệ](docs/NGHIEM_THU.md), tách kết quả kiểm thử hồi quy khỏi bằng chứng cải thiện trên bộ độc lập. Công bố cả ca chưa đạt.

### PR 6 · Nhận diện và ghép FastAPI

- Kiểm tra phủ định, thứ tự, số lượng và so sánh hai thẻ. Nếu vị trí không khớp mã gợi ý, hỏi lại. Nếu giá đã đổi hoặc thẻ hết hiệu lực, trả lỗi 409.
- [FastAPI](app/main.py) ghép phiên, mô hình đang hoạt động, Identity, Catalog, Appointment, FAQ và phản hồi theo [thỏa thuận chung](docs/THONG_NHAT_TICH_HOP.md). Chuỗi migration có một đầu là `002_content`.
- [Kiểm thử tích hợp](tests/test_runtime.py) dùng PostgreSQL tạm, gói mô hình huấn luyện từ mẫu kiểm thử và HTTP giả lập. Cần kiểm tra với dịch vụ thật, Neon riêng và FAQ đã duyệt trước khi nghiệm thu. M0 và M3 đã hoàn thành 100/100 hội thoại mô phỏng. Cần bộ độc lập để nghiệm thu.

<a id="docker-ai"></a>

## Docker Compose

### Cấu hình AI dùng chung khi chạy Compose

**Cả nhóm cập nhật cấu hình AI trong tệp `pose.env` Huy đã gửi qua kênh riêng.** Trong ví dụ dưới đây, đặt tệp tại `env/pose.env` từ gốc repo. Git bỏ qua `env/*.env`. Giữ nguyên [ba tệp dịch vụ của từng thành viên](../../env/README.md). Trình khởi động `tools/be/run.py` chỉ nạp ba tệp đó, nên khi ghép AI cần truyền thêm `--env-file env/pose.env` cho Docker Compose.

| Biến trong `pose.env` | Cấu hình khi ghép nhóm |
| --- | --- |
| `AI_WITH_ENCODER` | Đặt `true` trước khi dựng ảnh cho M3. Chuẩn bị [trọng số MiniLM](docs/HUNG_ENCODER.md) trên máy chạy dịch vụ. |
| `AI_ENCODER_VERSION` | Dùng đúng revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42` của [encoder](app/ml/encoder-config.json). |
| `AI_RULES_VERSION`, `AI_FAQ_VERSION` | Dùng mã luật và chỉ mục FAQ khớp với bản đang hoạt động trong [registry](app/ml/). |
| `AI_FACILITY_CODE`, `AI_FACILITY_NAME` | Dùng cơ sở đã thống nhất cho Catalog và FAQ. |
| `AI_SPECIALTY_VERSION` | Do Quân quản lý. Để trống nếu chưa bật SVM 2. |
| `AI_SPECIALTY_SYMPTOMS_ENABLED` | Mặc định false. Chỉ bật với gói v3, policy đã duyệt đúng cơ sở và còn hiệu lực. |
| `DATABASE_URL` | Dùng kết nối ứng dụng tới `ai_db` qua TLS. Giữ `DATABASE_URL_UNPOOLED` riêng cho migration. |

Từ gốc repo, kiểm tra cấu hình mà không in giá trị bí mật. Chạy lệnh thứ hai sau khi đã có gói mô hình được kích hoạt, chỉ mục FAQ và các dịch vụ phụ thuộc.

```powershell
$compose = @('--env-file','env/quan.env','--env-file','env/huy.env','--env-file','env/hung.env','--env-file','env/pose.env','-f','infra/compose/compose.yaml','--profile','ai')
docker compose @compose config --quiet
docker compose @compose up -d --build ai
```

Compose gắn `services/ai/artifacts/releases` ở chế độ chỉ đọc. Tệp môi trường cấu hình kết nối và phiên bản. Quyết định chọn M3 nằm trong bản khóa của SVM 1. Không gửi thông tin kết nối qua Git, PR hoặc ảnh chụp màn hình. Chỉ dùng `DATABASE_URL_UNPOOLED` khi chạy Alembic riêng. Huấn luyện và chấm 144 câu chạy ngoại tuyến, không cần kết nối Neon.

### Kiểm tra riêng container AI

Từ gốc kho mã, dùng cấu hình riêng để thử container mà không cần biến môi trường của ba thành viên. Profile `ai` cũng được ghép vào [Compose chung](../../infra/compose/compose.yaml). Không dịch vụ nào phụ thuộc vào readiness của AI.

```powershell
docker compose -f infra/compose/compose.ai.yaml --profile ai up -d --build ai
curl.exe -i http://127.0.0.1:8010/ai/health
curl.exe -i http://127.0.0.1:8010/admin/models
docker compose -f infra/compose/compose.ai.yaml --profile ai down
```

Khi chưa cấu hình bản phát hành, mong đợi `503 AI_NOT_READY` cho health và 401 cho yêu cầu quản trị thiếu token. Docker sẽ đánh dấu container chưa sẵn sàng. Kiểm tra chức năng tìm lịch trên Web ở `/patient/appointments/new`. Dừng riêng AI không làm dừng Web.

<a id="chay-fastapi"></a>

## Chạy FastAPI trên máy cá nhân

Chạy từ `services/ai/` với Python 3.13. Ví dụ trên PowerShell dùng trực tiếp Python của môi trường ảo.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Trên Linux hoặc macOS dùng `.venv/bin/python`. Mở [Swagger UI](http://127.0.0.1:8010/docs) để xem các tuyến đã đăng ký. Đặt `AI_DOCS_ENABLED=false` để tắt trang tài liệu và OpenAPI do FastAPI sinh.

Ứng dụng nhận ba POST của bệnh nhân qua Envoy và có hai tuyến nội bộ `GET /ai/health` và `GET /admin/models`. Mặc định kiểm tra sẵn sàng trả `503 AI_NOT_READY` khi chưa có đủ mô hình và dịch vụ phụ thuộc. Có thể [phát lại các mẫu POST](../../contracts/http/ai-examples/) ở cổng 8011 để thử giao diện. Máy chủ mẫu chạy riêng, không cần token, MiniLM hoặc Neon.

### Kiểm tra trước khi mở PR

Từ `services/ai/`, chạy các lệnh tương ứng với [workflow AI](../../.github/workflows/ai-contracts.yml).

```powershell
.\.venv\Scripts\python.exe -m ruff check app training tests alembic/versions mock_api.py
.\.venv\Scripts\python.exe -m ruff format --check app training tests alembic/versions mock_api.py
.\.venv\Scripts\python.exe -m pytest tests -q
```

Các bài kiểm tra ở giai đoạn 1 đối chiếu OpenAPI và Pydantic với các mẫu hợp lệ, mẫu sai, kiểm tra trạng thái phục vụ và phát lại mẫu. Kết quả này chưa đo độ chính xác của mô hình hoặc xác nhận việc lưu dữ liệu trên Neon.


## Gói tương thích r4 — 01/01/2027

Xem [dữ liệu, xuất–nhập gói và rollback](docs/MODEL_PACKAGING.md). r4 khóa tiền xử lý cùng mô hình và bổ sung ZIP chung M3/SVM 2/FAQ. Policy nghiên cứu là DRAFT, chưa kiểm định lâm sàng. AI_INTENT_VERSION chọn release đã đăng ký mà không đổi active chung. Số đo r3 giữ nguyên, r4 không train lại.
