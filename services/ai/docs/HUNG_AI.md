# Kế hoạch phần việc của Hưng trong HQH Care AI

Võ Nguyễn Bảo Hưng phụ trách bộ mã hóa MiniLM dùng chung, truy xuất FAQ, xác thực, phản hồi, giải thích lịch, Envoy và giao diện chat cho bệnh nhân. Hưng kiểm thử độc lập trước. Sau đó Hưng, Huy và Quân họp để ghép mã và nghiệm thu toàn luồng.

Đây là kế hoạch triển khai. Chỉ ghi đạt khi có kết quả chạy kèm phiên bản mã và dữ liệu. Đường dẫn tương đối trong các mục kỹ thuật tính từ `services/ai/`, trừ các đường dẫn bắt đầu bằng `apps/`, `contracts/`, `docs/`, `infra/` hoặc `envoy/` tính từ gốc repo.

## Mục lục

- [Phạm vi theo phân công cuối kỳ](#pham-vi)
- [Thứ tự thực hiện và bàn giao](#ban-giao)
- [Giai đoạn 1 · Nghiên cứu nền tảng và thiết kế kiến trúc](#giai-doan-1)
- [Giai đoạn 2 · MiniLM dùng chung](#giai-doan-2)
- [Giai đoạn 3 · Xây dựng và kiểm duyệt dữ liệu](#giai-doan-3)
- [Giai đoạn 4 · PostgreSQL trên Neon và Alembic](#giai-doan-4)
- [Giai đoạn 5 · Truy xuất và đánh giá FAQ](#giai-doan-5)
- [Giai đoạn 6 · Identity, phản hồi, giải thích và Envoy](#giai-doan-6)
- [Giai đoạn 7 · ChatWidget trên Web bệnh nhân](#giai-doan-7)
- [Giai đoạn 8 · Kiểm thử và bàn giao](#giai-doan-8)
- [Để lại cho buổi họp ba người](#hop-nhom)
- [Tài liệu đối chiếu](#tai-lieu)

**Ưu tiên chất lượng và độ hoàn thiện.** Hưng không đặt hạn thời gian cố định. Mỗi mốc cần có đầu ra, người nhận và bằng chứng kiểm thử trước khi chuyển sang phần phụ thuộc.

<a id="pham-vi"></a>

## Phạm vi theo phân công cuối kỳ

- Cung cấp MiniLM dùng chung, biên soạn dữ liệu và so sánh BM25 với MiniLM trên 96 truy vấn cho 48 FAQ.
- Tích hợp Identity và Envoy, quản lý dữ liệu FAQ và quyền sử dụng phản hồi.
- Xây dựng ChatWidget, giải thích lịch và kiểm tra sự kiện chuyển sang đặt lịch bằng dữ liệu mẫu.
- Kiểm thử riêng từng thành phần, ghi kết quả thực nghiệm và chuẩn bị kịch bản đánh giá trải nghiệm.

### Phần cải tiến Hưng đã chọn thêm

Ưu tiên hoàn thành yêu cầu gốc. Các thử nghiệm bổ sung gồm PyTorch và ONNX Runtime, Hybrid RRF, 60 truy vấn hiệu chỉnh riêng, chia đoạn câu dài và BM25 dự phòng. Báo kết quả hai phương pháp bắt buộc BM25 và MiniLM riêng trước khi đánh giá Hybrid.

Các lựa chọn triển khai thêm gồm script tải trọng số, lịch sử phản hồi, tự chuyển phiên bản FAQ và nút “Tra lại”. Không tăng chỉ tiêu dữ liệu của nhóm hay tự đổi hợp đồng API.

<a id="ban-giao"></a>

## Thứ tự thực hiện và bàn giao

Xem [biên bản kiểm tra phần riêng trên nhánh `hung/ai`](HUNG_HANDOFF.md) để phân biệt kết quả đã chạy, ca chờ Neon và việc ghép nhóm.

Theo tài liệu phân công, nhánh đề xuất là `feat/ai-embedding-chat` từ `develop`. Huy duyệt mã Hưng, Hưng duyệt mã Quân. Các số PR bên dưới là thứ tự ghép trong tài liệu.

**Mốc mẫu đầu tiên.** Chuẩn bị `encode(texts)`, vector và FAQ mẫu cho Huy, Quân. Chuẩn bị ngay `ChatWidget` tối thiểu, kiểu `Handoff`, hàm `onHandoff` và thẻ mẫu để Quân thử sự kiện chọn thẻ. Ghi rõ dữ liệu mô phỏng. Hưng có thể kiểm tra bằng callback giả trước buổi họp.

**PR 03 · Encoder và FAQ.** Sau mốc mẫu, soạn dữ liệu, chuẩn bị `002_content`, xác thực IA-010, encoder 384 chiều và kiểm thử FAQ. Hoàn thành đối chứng BM25 và MiniLM trước khi thử Hybrid. Gửi kèm cách chạy, kết quả và giới hạn.

**PR 06 · Giao diện.** Hoàn thiện giải thích, phản hồi, Envoy và ChatWidget. Kiểm thử trước khi nối `onHandoff` của Quân. Quân phụ trách PR 07 kiểm tra toàn luồng. Hưng chuẩn bị thử nghiệm người dùng và vòng cải thiện FAQ.

### Tám giai đoạn theo nội dung

Các mục dưới đây nhóm theo chủ đề. Dùng thứ tự bàn giao ở trên để chuẩn bị sớm phần người khác cần, kể cả khi chi tiết nằm ở giai đoạn sau.

1. Nghiên cứu nền tảng và thiết kế kiến trúc.
2. Xây dựng bộ mã hóa MiniLM.
3. Soạn và kiểm duyệt dữ liệu.
4. Thiết kế cơ sở dữ liệu và migration.
5. Truy xuất FAQ và so sánh BM25 với MiniLM.
6. Xác thực, phản hồi, giải thích lịch và Envoy.
7. Xây dựng ChatWidget.
8. Kiểm thử, bàn giao, thử nghiệm với người dùng và so sánh V1 với V2.

<a id="giai-doan-1"></a>

## Giai đoạn 1 · Nghiên cứu nền tảng và thiết kế kiến trúc

**Mục tiêu.** Xác định dữ liệu đi qua từng thành phần, ai giữ trạng thái và cách kiểm chứng phần Hưng khi chưa ghép mã. Phân biệt nhận diện ý định, truy xuất nội dung đã duyệt và điều phối nhiều lượt.

### 1.1. Kiến trúc FAQ và giới hạn của luồng hiện tại

Trong `services/ai/app/`, `dialogue/runtime.py` nhận hàm `faq` từ bên ngoài. Với câu hỏi thủ tục, `dialogue/interrupt.py` gọi `faq(text, intent, slots, cid)`. Chuỗi có nội dung được coi là `RETRIEVE_FAQ`, còn kết quả rỗng thành `DATA_UNAVAILABLE`.

`schemas.py` có `ASK_CLARIFICATION`, nhưng nhánh FAQ chưa phát hành động này. `db/sessions.py` chưa có trường riêng cho các chủ đề FAQ đang chờ. Vì vậy, trả câu hỏi dưới dạng chuỗi chưa đủ để tiếp tục đúng chủ đề ở lượt sau.

**Quyết định của Hưng.** Tách phần truy xuất FAQ khỏi bộ điều phối hội thoại. Module nhận ngữ cảnh từ bên gọi và trả kết quả có cấu trúc. Lớp chuyển đổi giữ nguyên cách gọi của Quân. Hưng kiểm thử từng phần độc lập.

- `ANSWER` trả lời kèm mã FAQ và nguồn đã duyệt. Lớp chuyển đổi ghép nội dung và nguồn thành chuỗi.
- `CLARIFY` trả câu hỏi làm rõ cùng các chủ đề ứng viên. Lớp chuyển đổi hiện chỉ chuyển được câu hỏi. Kiểm thử lượt sau bằng cách truyền các chủ đề vào module, chưa thể xác nhận luồng thật lưu được ngữ cảnh.
- `NO_MATCH` là kết quả nội bộ khi không có nội dung phù hợp. Với giao diện hiện tại, trả `None` chỉ giúp kiểm thử thông báo thiếu hướng dẫn. Luồng thật cần phân biệt kết quả này với lỗi nguồn theo mục 1.5.

### 1.2. Nền tảng truy xuất

BM25 xếp hạng theo từ khóa, có xét độ hiếm của từ và độ dài văn bản. MiniLM mã hóa câu thành vector 384 chiều. Sau khi chuẩn hóa L2, tích vô hướng của hai vector bằng độ tương đồng cosine. Điểm của hai phương pháp khác thang đo và không trực tiếp biểu thị xác suất đúng.

**Đánh giá theo yêu cầu của nhóm.** Chạy riêng từng phương pháp trên cùng 48 FAQ và 96 truy vấn độc lập. Recall@3 đo tỷ lệ câu có đáp án đúng trong ba kết quả đầu. MRR là trung bình nghịch đảo thứ hạng đáp án đúng, tính 0 nếu không tìm thấy. Ghi thời gian truy xuất và phân tích lỗi.

**Ba cấu hình đã chọn.** FAQ-M1 dùng BM25, FAQ-M2 dùng MiniLM với cosine, FAQ-M3 kết hợp hai bảng xếp hạng bằng Reciprocal Rank Fusion (RRF). M3 là phần Hưng nghiên cứu thêm. Mọi cấu hình dùng cùng tập FAQ hợp lệ và chỉ xếp hạng mỗi mã FAQ một lần.

**Đề xuất cách so sánh.** Chọn ngưỡng hỏi lại và tham số RRF trên tập hiệu chỉnh riêng. Khóa cấu hình trước khi đo 96 truy vấn. Thử thêm câu mơ hồ và ngoài phạm vi để kiểm tra `CLARIFY` và `NO_MATCH`. Đo độ trễ của M3 từ lúc nhận câu đến khi hợp nhất kết quả.

### 1.3. Công nghệ và giới hạn triển khai

`services/ai/Dockerfile` dùng Python 3.13 trên CPU. `infra/compose/compose.ai.yaml` gắn thư mục phát hành ở chế độ chỉ đọc. Các tệp requirements hiện chưa khai báo thư viện chạy MiniLM. Đề xuất nạp trọng số đã khóa phiên bản từ thư mục cục bộ và kiểm tra khởi động khi không có mạng.

Theo `services/ai/docs/NGHIEM_THU.md`, toàn dịch vụ cần p95 API tối đa 2 giây. Ghi RAM đỉnh để tham khảo. Hưng đo riêng encoder và chỉ mục FAQ trước. Số đo toàn dịch vụ cần kiểm tra lại sau khi ghép mã.

**Quyết định của Hưng.** So sánh PyTorch và ONNX Runtime trên CPU cho cùng một bản MiniLM. Đo từng backend trong tiến trình riêng để tránh tính cả hai bản mô hình vào RAM. Bản phục vụ chỉ nạp một backend.

**Quy trình đề xuất.** Giữ nguyên trọng số, tokenizer, cách gộp token, chuẩn hóa, tập câu tiếng Việt và số luồng. Đo thời gian nạp, lần gọi đầu, p50 và p95 sau khi làm nóng, RAM đỉnh và độ tương đồng giữa các cặp vector. Thử cả một câu và một lô câu. Kiểm tra thêm những truy vấn bị đổi thứ hạng FAQ trên tập hiệu chỉnh.

Chọn backend trước khi so sánh ba phương pháp FAQ. Nếu thay encoder, tạo lại chỉ mục và ghi phiên bản để Huy và Quân đồng bộ vector phụ thuộc. Tài liệu tham khảo của [Sentence Transformers](https://www.sbert.net/docs/sentence_transformer/usage/efficiency.html).

### 1.4. Thiết kế module và dữ liệu trao đổi

- `app/ml/encoder.py` cung cấp `encode(texts)` cho cả nhóm. Giữ thứ tự đầu vào, trả ma trận hữu hạn N × 384, mỗi hàng chuẩn L2 bằng 1 với sai số tuyệt đối 10⁻⁴. `app/nlu/features.py` đã chuẩn hóa văn bản, còn `training/train_specialty.py` truyền thẳng danh sách. Cần kiểm tra tính nhất quán trên cả hai đường gọi.
- `training/index_faq.py` tạo chỉ mục từ nội dung đã duyệt. Ghi phiên bản FAQ, encoder và quy tắc xử lý văn bản để kiểm tra tương thích khi nạp.
- `app/retrieval/faq.py` lọc theo cơ sở, trạng thái duyệt và thời điểm truy vấn, xếp hạng rồi trả kết quả có cấu trúc. `app/response/templates.py` diễn đạt câu trả lời kèm nguồn.
- `training/eval_faq.py` đọc riêng truy vấn và đáp án. Báo kết quả từng phương pháp và các ca sai khác.

**Căn cứ từ `HQH_Care_AI_Kien_truc.docx`.** Mục 04 yêu cầu nguồn đã duyệt, đúng cơ sở, còn hiệu lực. Mục 07 đặt chủ đề, nội dung theo phiên bản và cách diễn đạt tương đương trong ba bảng FAQ trên Neon. Tệp mô hình và dữ liệu đã khóa nằm ngoài cơ sở dữ liệu. Khi quay lui, phần Quyết định yêu cầu khôi phục phiên bản FAQ tương thích.

**Hưng chọn kết hợp PostgreSQL và chỉ mục theo phiên bản.** Với mỗi lượt tra FAQ mới, đọc từ Neon các phiên bản được duyệt, đúng cơ sở và còn hiệu lực. Chỉ xếp hạng những cặp mã FAQ và mã phiên bản có trong cả danh sách này lẫn chỉ mục đang chạy. Mục bị rút duyệt bị loại từ lần tra mới tiếp theo, kể cả khi quay lui chỉ mục. Bản mới cần có trong chỉ mục phát hành trước khi được sử dụng.

### 1.5. Luồng xử lý và trường hợp lỗi

**Khi không xác minh được nguồn**, không trả câu trả lời từ chỉ mục cũ. Nếu chỉ truy vấn FAQ bị gián đoạn và phiên vẫn ghi được, báo tạm thời chưa tra được. Nếu mất kết nối đến cả kho phiên, API có thể trả HTTP 503. Giữ lối tìm lịch thủ công.

**Phân biệt lỗi với thiếu căn cứ.** Khi truy vấn thành công nhưng không có FAQ đủ căn cứ, module trả `NO_MATCH`. `app/dialogue/interrupt.py` hiện chuyển `None` thành `DATA_UNAVAILABLE`. Hợp đồng API phân biệt hai trạng thái. Hưng kiểm thử riêng kết quả nội bộ và ghi nhận điểm cần thống nhất với Quân khi ghép mã.

**Gửi lại và tra mới.** `app/dialogue/manager.py` có thể trả kết quả đã lưu trước khi chạy FAQ. Khi mất phản hồi, gửi lại đúng `request_id` và nội dung. Nếu đã nhận kết quả và muốn kiểm tra nguồn hiện tại, phải tạo lượt mới. Kết quả cũ không chứng minh FAQ vẫn còn hiệu lực.

**Hưng chọn nút “Tra lại”.** Khi nguồn FAQ tạm gián đoạn và lượt chat đã có kết quả, hiện thông báo kèm nút để người dùng chủ động tra lại cùng câu hỏi với `request_id` mới và phiên bản ngữ cảnh hiện tại. Không tự gửi. Khi chưa nhận được phản hồi, dùng “Gửi lại” với mã cũ.

**Điều kiện ghép FAQ với FSM.** Hưng kiểm tra riêng bốn kết quả. Quân cùng Hưng thử trên hội thoại thật và Huy đối chiếu `contracts/http/ai.openapi.json`. Khi cần thay đổi hợp đồng, Huy cập nhật schema và mẫu trong cùng PR.

- Có câu trả lời thì dùng `RETRIEVE_FAQ` kèm nguồn. Câu mơ hồ cần `ASK_CLARIFICATION`, lưu chủ đề đang chờ và tiếp tục đúng điều kiện tìm lịch sau khi làm rõ.
- Truy vấn thành công nhưng thiếu căn cứ thì hỏi lại nếu có thể làm rõ, nếu không thì báo chưa có hướng dẫn. Thống nhất cách ánh xạ `NO_MATCH` với nhóm. Không hiện “Tra lại” chỉ vì thiếu FAQ.
- Khi nguồn FAQ tạm gián đoạn, cần tín hiệu phân biệt lỗi nguồn với thiếu căn cứ. `Reply` hiện chưa có mã nguyên nhân riêng. Chỉ hiện “Tra lại” khi phân biệt được, không dò chuỗi thông báo. Kiểm thử bằng mẫu trước, nghiệm thu thật sau khi ghép.

### 1.6. Chiến lược kiểm thử độc lập

- **Encoder.** Dùng cùng bộ câu tiếng Việt để kiểm tra kích thước, chuẩn L2, thứ tự và chênh lệch kết quả giữa PyTorch và ONNX Runtime.
- **FAQ.** Kiểm tra hỏi lại nhiều lượt bằng ngữ cảnh mẫu. Rút duyệt một bản sau khi nạp chỉ mục, tra bằng lượt mới và xác nhận bản đó bị loại. Thử sai cơ sở, hết hạn, lệch phiên bản và mất kết nối.
- **Chỉ dùng Neon test cho kiểm thử cơ sở dữ liệu.** Dùng `isolated_db` trong `tests/conftest.py` với `AI_TEST_DATABASE_URL` trỏ trực tiếp tới Neon test qua TLS. Tạo schema riêng từng ca và dọn sau khi chạy. Nếu thiếu kết nối, ghi nhận chưa kiểm chứng. Không chuyển sang SQLite, PostgreSQL cục bộ hoặc dữ liệu dùng chung.
- **Identity và phản hồi.** Mô phỏng token hết hạn, sai vai trò, tin không thuộc người gửi, quyền xem xét có nhưng quyền dùng để học bị từ chối. Kiểm tra mẫu bị loại khỏi bản xuất.
- **ChatWidget.** Dùng Vitest và React Testing Library kiểm tra hai loại gửi lại, bấm liên tiếp, tin đến muộn, đổi tài khoản và đường về bộ lọc thủ công. Xác nhận không tự gửi lại hoặc tự giữ chỗ.

**Kiểm tra migration.** Dùng kết nối cô lập để nâng tới `002_content` sau đầu hiện hành (`003_models` nếu chưa đổi). Xác nhận đủ năm bảng của Hưng, kiểm tra hạ và nâng lại trong schema thử. `chat_db` hiện dừng ở `001a` và `db_engine` chỉ nhận SQLite hoặc PostgreSQL cục bộ. Giữ nguyên hai fixture này.

<a id="giai-doan-2"></a>

## Giai đoạn 2 · MiniLM dùng chung

### 2.1. Hợp đồng và môi trường đo

Giữ nguyên trọng số `paraphrase-multilingual-MiniLM-L12-v2`. Huy, Quân và Hưng gọi cùng `encode(texts)`. Dùng một bản mô hình trong mỗi tiến trình phục vụ. Kiểm thử riêng encoder bằng câu tiếng Việt và tệp trọng số cục bộ, không cần kết nối cơ sở dữ liệu.

**Hưng chọn Windows và Docker Linux.** Phát triển và gỡ lỗi trên Windows. Kiểm tra cùng bộ câu trên cả hai môi trường. Dùng số đo Docker Linux với Python 3.13 làm kết quả chính thức. Windows hiện mặc định Python 3.14.4, `py -0p` còn liệt kê 3.12.14. Dự kiến dùng môi trường 3.13 riêng cho dự án để giảm sai khác.

Đo PyTorch và ONNX Runtime trong hai tiến trình tách biệt trên cùng máy. Ghi rõ CPU, giới hạn RAM và CPU của Docker, phiên bản thư viện, kích thước lô. Tách thời gian chuẩn bị mô hình khỏi thời gian nạp và xử lý câu.

### 2.2. Cách MiniLM tạo vector câu

Theo [cấu hình mô hình gốc](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), bộ tách token tạo chuỗi tối đa 128 token, kể cả token đặc biệt. Transformer tạo vector theo ngữ cảnh cho từng token. Mean pooling lấy trung bình các vector theo mặt nạ, bỏ phần đệm. Chuẩn hóa L2 theo hợp đồng nhóm để mỗi câu có một vector 384 chiều dài bằng 1.

**Kiểm chứng.** Cùng một câu khi chạy riêng và khi ghép lô với câu dài hơn cần cho vector gần trùng nhau. So sánh cả hai backend để phát hiện lỗi xử lý phần đệm. Kiểm thử sát giới hạn 128 token bằng chính tokenizer của mô hình.

**Hưng chọn chia đoạn cho truy vấn FAQ dài.** Giữ nguyên hợp đồng một vector cho mỗi đầu vào của `encode(texts)`. Chỉ module FAQ tách tin nhắn thành đoạn trước khi gọi encoder. Tin ngắn giữ nguyên, tin dài ưu tiên ranh giới câu. Nếu một câu vẫn quá dài, chia tiếp theo ngân sách token thực tế, tính cả token đặc biệt.

**Tổng hợp và kiểm thử.** Gắn từng đoạn với tin gốc, gộp kết quả trùng mã FAQ và hỏi lại nếu có nhiều chủ đề phù hợp. Thử câu hỏi nằm cuối tin, câu dài thiếu dấu câu, phủ định ở ranh giới và hai chủ đề khác nhau. Kiểm tra không mất phần cuối, không lặp đáp án. Đo thêm độ trễ theo số đoạn.

**Giới hạn.** Cách chia này chỉ áp dụng khi câu đã được chuyển đến FAQ. Cần ghi nhận riêng trường hợp bộ nhận diện ý định bỏ sót câu hỏi ở cuối tin để bàn với Huy khi ghép mã.

### 2.3. Tiền xử lý tiếng Việt

**Hưng giữ nguyên quy tắc của nhóm.** Dùng `normalize` trong `app/nlu/features.py` để chuẩn hóa Unicode NFC, áp dụng `casefold()` và gộp khoảng trắng. Giữ dấu tiếng Việt, phủ định, ký hiệu giá, viết tắt và lỗi gõ. Không thêm nhánh bỏ dấu, từ điển teencode hay tự sửa lỗi. Vẫn đo riêng lỗi trên câu không dấu và sai chính tả. Giữ các biến thể cùng họ câu trong cùng tập.

### 2.4. Thiết kế `app/ml/encoder.py`

**Đề xuất vòng đời.** Khi nhập module, chưa nạp trọng số. Các lệnh huấn luyện nạp khi gọi `encode(texts)` lần đầu. Với dịch vụ cần MiniLM, cung cấp hàm nạp và chạy thử trước khi báo sẵn sàng. Dùng cùng cơ chế khởi tạo có khóa để hai yêu cầu đồng thời không tạo hai bản trong một tiến trình. Chỉ chuyển backend khi khởi động tiến trình mới.

**Kiểm thử riêng.** Gọi đồng thời từ hai nơi, xác nhận chỉ nạp một lần. Thử đầu vào rỗng, lô nhiều câu, thiếu tệp, sai phiên bản và lỗi nạp. Đối chiếu `app/main.py` và `app/api/system.py` khi họp nhóm để ghép tín hiệu sẵn sàng.

**Hưng chọn tự động chuyển FAQ sang BM25 khi MiniLM lỗi.** Chỉ chuyển nếu luồng hiện tại hoạt động độc lập với encoder, BM25 đã kiểm chứng có ngưỡng riêng, chỉ mục khớp bản FAQ và Neon xác nhận được các bản hợp lệ. Ghi lý do và phương pháp thực tế. Thiếu căn cứ vẫn hỏi lại hoặc trả `NO_MATCH`.

**Giới hạn và kiểm thử.** Không dùng BM25 để thay bộ phân loại M3 của Huy hoặc SVM 2 của Quân. Khi mất nguồn xác minh hoặc thiếu phụ thuộc bắt buộc, báo gián đoạn. Mô phỏng lỗi encoder với từng điều kiện trên. Khi đo M2 hoặc M3 của FAQ, ghi riêng lần lỗi, không tính kết quả BM25 thay thế vào chất lượng của hai cấu hình đó.

### 2.5. Trọng số và phiên bản PyTorch, ONNX Runtime

**Hưng chọn ONNX chính thức.** Dùng `onnx/model.onnx` từ [kho MiniLM trên Hugging Face](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/main/onnx). Khóa cùng mã sửa đổi với bản PyTorch, dùng chung tokenizer và quy tắc chuẩn hóa. Kiểm tra đầu ra trước khi áp dụng mean pooling và chuẩn hóa L2 để tránh xử lý hai lần.

Chuẩn bị trước tệp cục bộ cho Windows và Docker. `services/ai/artifacts/` đã được Git bỏ qua. Compose gắn `artifacts/releases` ở chế độ chỉ đọc. Ghi mã phiên bản, nguồn, mã kiểm tra tệp và phiên bản thư viện. Chỉ nạp backend đã chọn khi chạy dịch vụ. Kiểm tra khởi động encoder không cần mạng.

### 2.6. Đề xuất đo hiệu năng và độ chính xác

**Đo độc lập ở giai đoạn 2.** Dùng PyTorch làm mốc. Chạy cùng danh sách câu tiếng Việt trên mỗi backend trong tiến trình riêng. Bao gồm câu ngắn, không dấu, phủ định, sát giới hạn token và các lô có độ dài khác nhau. Lưu thời gian nạp, lần gọi đầu, CPU và RAM đỉnh.

**Đo sau khi làm nóng.** Đề xuất áp dụng cách đo của nhóm cho từng backend trên Docker Linux. Làm nóng 20 lượt rồi đo 200 lượt một câu, giữ thời gian cả lượt lỗi và báo số lỗi riêng. Báo p50 và p95 (giá trị thứ 190 sau khi sắp tăng). Đo riêng tốc độ xử lý theo lô. Đây là phép đo encoder, chưa chứng minh toàn API đạt p95 tối đa 2 giây.

**Kiểm tra tương đương.** Kiểm tra số chiều, giá trị hữu hạn, chuẩn L2, thứ tự và độ ổn định khi thay kích thước lô. Báo cosine nhỏ nhất và trung vị giữa các cặp vector, sai lệch tuyệt đối lớn nhất và các câu đổi thứ hạng trên bộ ví dụ cố định.

**Xác nhận lại ở giai đoạn 5.** Khi có chỉ mục và tập hiệu chỉnh, tạo vector câu hỏi và FAQ riêng cho từng backend. So sánh kết quả đầu tiên, ba vị trí đầu và quyết định trả lời hoặc hỏi lại. Xem xét từng ca thay đổi trước khi khóa lựa chọn. Giữ riêng 96 truy vấn kiểm thử.

**Hưng ưu tiên RAM đỉnh thấp hơn** khi chất lượng tương đương và cả hai cấu hình đều đạt mục tiêu hiệu năng. So sánh trong cùng điều kiện trên Docker Linux. Đề xuất chạy ba lần và báo từng lần cùng trung vị. Nếu chênh lệch RAM nằm trong dao động giữa các lần đo, dùng p95 để phân định. Giai đoạn 2 chỉ chọn tạm thời. Xác nhận lại chất lượng FAQ ở giai đoạn 5 và mức dùng tài nguyên toàn dịch vụ khi nhóm tích hợp.

### 2.7. Đóng gói và bàn giao encoder

**Đầu ra đề xuất.** Mã `app/ml/encoder.py`, `tests/test_encoder.py`, danh sách phiên bản thư viện, hướng dẫn Windows và Docker, kết quả đo hai backend và tệp mô tả phiên bản. Kèm câu tiếng Việt mẫu có mã, vector tham chiếu theo đúng thứ tự và dung sai so sánh. Dùng ví dụ độc lập với 96 truy vấn kiểm thử FAQ.

**Cách nghiệm thu độc lập.** Chuẩn bị môi trường sạch, nạp mô hình từ ổ đĩa, chạy cùng bộ mẫu qua `app/nlu/features.py` và `training/train_specialty.py`. Kiểm tra số chiều, chuẩn L2 và độ lệch so với vector tham chiếu theo từng đường gọi. Đối chiếu `--encoder-version` trong lệnh huấn luyện với mã trong gói và `AI_ENCODER_VERSION` khi chạy dịch vụ.

**Hưng chọn script tự động chuẩn bị mô hình.** Một lệnh tải đúng bản đã khóa từ Hugging Face, kiểm tra tệp và lưu trong `artifacts/`. Khi chạy lại, dùng lại tệp hợp lệ và báo rõ tệp thiếu hoặc sai. Nghiệm thu bằng cách chạy lại encoder khi không có mạng sau lần chuẩn bị đầu tiên. Không đưa trọng số vào Git.

**Bàn giao sớm.** Kèm vector và FAQ mẫu, thẻ lịch mẫu, `ChatWidget` tối thiểu và chữ ký `onHandoff` theo mốc đầu tiên. Ghi rõ dịch vụ nào được gọi thật và phần nào dùng mô phỏng.

<a id="giai-doan-3"></a>

## Giai đoạn 3 · Xây dựng và kiểm duyệt dữ liệu

### 3.1. Phần Hưng tự chuẩn bị

Theo `services/ai/data/README.md`, Hưng đóng góp 320 câu ý định (8 nhãn × 40 câu), 52 câu chuyên khoa (13 họ × 4 cách gọi), 16 FAQ có nguồn, 32 truy vấn đánh giá và 33 hội thoại có đáp án từng lượt. Dành riêng ca mơ hồ hoặc cần thêm ngữ cảnh cho kiểm thử hội thoại.

**Đối chiếu hiện trạng.** Hai thư mục nháp của Huy và Quân có tổng cộng 640 câu ý định, 108 câu chuyên khoa, 32 FAQ và 67 hội thoại. Các bản nháp do AI soạn và chưa duyệt. Hưng rà phần Quân, Huy rà phần Hưng. Lưu nguồn thật, mã họ câu và ý kiến rà soát riêng. Không dùng bản nháp đã xem để chứng minh chất lượng trên dữ liệu độc lập.

**Hưng chọn AI soạn nháp, con người kiểm duyệt.** Đề xuất lưu tại `services/ai/data/drafts/hung/`, ghi `ai_draft_hung` cho mẫu AI soạn. Hưng rà nghĩa và độ tự nhiên trước khi Huy kiểm tra chéo. Kiểm tra tự động không thay thế việc duyệt. Ghi nhận xét và quyết định duyệt riêng để giữ nguyên định dạng CSV.

### 3.2. Bộ 320 câu nhận diện ý định

Mỗi nhãn có 40 câu. Bốn nhãn hỏi thông tin gồm `ASK_SERVICE`, `ASK_PRICE`, `ASK_LOCATION`, `ASK_PROCEDURE`. Bốn nhãn thao tác gồm `FIND_SLOT`, `UPDATE_REQUEST`, `SELECT_OPTION`, `STOP_OR_RESET`. Tệp `intent_examples.csv` dùng UTF-8 với các cột `id,text,intent,group_id,source`.

**Phân bổ hiện có.** Mỗi nhãn của Huy gồm 20 họ × 2 câu, của Quân gồm 10 họ × 4 câu. Họ câu gồm những cách diễn đạt lại cùng một yêu cầu gốc. Đối chiếu cả ba tệp để nhận diện họ trùng, kể cả khi mã khác nhau.

**Điều kiện nghiệm thu.** Sau khi gộp, kiểm tra từng nhãn có thể chia 84 câu học, 18 câu hiệu chỉnh và 18 câu kiểm thử bằng `training/split.py` mà không tách họ. Nếu không đạt, rà lại dữ liệu trước khi khóa.

**Hưng chọn 15 họ mỗi nhãn.** Mỗi nhãn gồm 10 họ có 2 câu và 5 họ có 4 câu, tổng 120 họ và 320 câu. Nếu chưa có họ trùng giữa các tệp, mỗi nhãn của nhóm có 30 cặp và 15 nhóm bốn câu. Về số lượng, mỗi tập 18 câu có thể lấy 5 cặp và 2 nhóm bốn câu. Kiểm tra lại sau khi rà trùng họ.

### 3.3. Bộ 52 câu chuyên khoa

**Phân bổ theo số họ còn thiếu.** Hai tệp `data/drafts/specialties.csv` và `data/drafts/quan/specialties.csv` đã có 7 họ cho từng khoa Tai Mũi Họng, Mắt, Da liễu và 6 họ Tim mạch. Để đạt 10 họ mỗi khoa, Hưng cần lần lượt 3, 3, 3 và 4 họ, mỗi họ 4 câu. Kiểm tra lại sau khi Quân chốt nhãn và Huy đối chiếu mã Catalog.

Chỉ dùng tên dịch vụ hoặc cách gọi chuyên khoa rõ nghĩa. Không suy khoa từ triệu chứng. Giữ các biến thể cùng họ trong cùng tập và tách khỏi 320 câu ý định. Quân tổng hợp bộ 160 câu theo tỷ lệ 112/16/32.

**Giới hạn đã chốt.** Hưng chỉ soạn 52 câu thuộc 13 họ chuyên khoa. Không bổ sung tập ca mơ hồ riêng cho SVM 2. Quyết định này không thay đổi các ca hỏi lại của FAQ.

### 3.4. Kho FAQ và 16 mục Hưng phụ trách

Huy đã soạn 16 mục về cách dùng trợ lý và thẻ lịch. Quân đã soạn 16 mục chủ yếu về tài khoản, hồ sơ, đặt lịch và thanh toán. Chưa thấy mục trực tiếp trả lời câu “Cần mang giấy tờ gì?” trong `tests/README.md` hoặc chỉ đường trong cơ sở.

**Hưng chọn chia đều 16 FAQ.** 4 mục về giấy tờ và chuẩn bị trước khi đến, 4 mục về điều kiện tiếp nhận và check-in, 4 mục về địa điểm và đường đi, 4 mục về vé hàng chờ và gọi lượt. Đối chiếu BR-13, RL-08 trong BRD và tránh lặp QD-F12 về người tiếp nhận. Tách quy định mô phỏng để nhóm duyệt trước khi lập chỉ mục.

Theo mục mở đầu của `docs/HQH_Care_BRD_9_Service_v5_20261017.md`, HQH Care mô phỏng một cơ sở ngoại trú với dữ liệu giả. FAQ cần loại nội dung sai cơ sở, chưa duyệt hoặc hết hạn trước khi xếp hạng. Giá và dịch vụ hiện do Catalog trả lời qua `app/dialogue/interrupt.py`.

**Nguồn FAQ.** Ưu tiên tài liệu dự án và đối chiếu với chức năng đã triển khai. Khi thiếu quy định nghiệp vụ, nhóm có thể bổ sung quy định mô phỏng riêng của HQH Care. Ghi rõ loại nguồn, tài liệu tham chiếu, cơ sở và thời hạn áp dụng. Chỉ đưa bản đã duyệt vào chỉ mục.

**Kiểm tra dữ liệu.** Hưng đóng góp 16 FAQ và 32 cách hỏi, rà bản nháp của Quân và tổng hợp 48 FAQ của nhóm. Hai tệp nháp hiện đặt câu hỏi đánh giá cạnh câu trả lời. Khi tổng hợp, tách 96 truy vấn cùng mã đáp án ra khỏi chỉ mục và quá trình chọn ngưỡng.

### 3.5. Truy vấn đánh giá FAQ

**Bộ kiểm thử.** Hai tệp nháp của Huy và Quân có 64 truy vấn đã điền. Hưng soạn 32 truy vấn cho 16 mục, mỗi mục hai cách hỏi. Khi duyệt, kiểm tra mỗi câu có đúng một mã FAQ đích, loại trùng hoặc thay câu từng dùng để điều chỉnh hệ thống. Chỉ chấm bộ 96 câu sau khi khóa cấu hình.

**Hưng chọn 60 truy vấn hiệu chỉnh.** Mỗi FAQ có một cách hỏi riêng, tổng cộng 48 câu có đáp án, thêm 6 câu mơ hồ và 6 câu ngoài phạm vi. Dùng để chọn ngưỡng và tham số RRF. Kiểm tra trùng lặp với kho tri thức và bộ kiểm thử. Không đưa vào chỉ mục hoặc tính chung với Recall@3 và MRR của 96 truy vấn.

### 3.6. Bộ 33 kịch bản hội thoại

Trong các bản nháp, Huy có 8 câu hỏi thông tin một lượt và 26 ca bắt đầu bằng tìm lịch. Cả 33 ca của Quân đều bắt đầu bằng đổi điều kiện. Chưa có chuỗi nhãn hỏi FAQ giữa lúc tìm lịch. Hai tệp chưa đánh dấu sáu nhóm nghiệm thu trong `tests/README.md`, nên cần đối chiếu lại khi Quân tổng hợp 100 ca.

**Hưng ưu tiên hội thoại nhiều lượt.** 10 ca FAQ trực tiếp, 15 ca hỏi chen rồi tiếp tục tìm lịch và 8 ca có bước gửi góp ý. Mỗi ca ghi trạng thái đầu, tin nhắn, ý định và kết quả mong đợi từng lượt. Góp ý là thao tác qua `POST /chat/feedback`, ghi kèm mã tin và quyền sử dụng mẫu, không tạo nhãn ý định thứ chín.

**Tiêu chí cho 15 ca hỏi chen.** Ghi điều kiện trước và sau từng lượt. Kiểm tra việc giữ ngày, khoa, dịch vụ, giờ, giới hạn phí và ưu tiên. Khi bệnh nhân sửa một điều kiện sau FAQ, chỉ thay điều kiện được yêu cầu. Đối chiếu riêng trường hợp thẻ cũ đã hết hiệu lực.

**Điều kiện tính 8 ca góp ý.** Mỗi ca phải có phiên, trạng thái ban đầu, ít nhất một lượt sinh tin cần đánh giá, `message_id`, thao tác góp ý, quyền và kết quả mong đợi. Không tính bài kiểm thử chỉ gọi API Feedback thành một hội thoại độc lập.

**Ghép bộ 100 ca.** Hưng gắn một nhóm nghiệm thu chính cho mỗi ca. Quân đối chiếu cùng 67 ca còn lại để đạt 25 thông thường, 15 lỗi gõ hoặc thiếu dấu, 15 mơ hồ, 20 hỏi chen hoặc đổi ý, 10 ngoài phạm vi và 15 lỗi nguồn, hết chỗ hoặc thẻ hết hạn. Phân bổ 10–15–8 theo nhiệm vụ riêng không tự bảo đảm các tổng này.

Hai người kiểm tra đầu vào, trạng thái và đáp án. Quân giữ bộ độc lập đã khóa. Ca đã xem để sửa chỉ dùng thử hồi quy. Khi rà soát dữ liệu, người thứ ba xử lý bất đồng.

#### Hỏi lại và tiếp tục tìm lịch

**Hưng chọn hỏi lại theo ngữ cảnh.** Khi có nhiều FAQ phù hợp, trợ lý hỏi rõ chủ đề và hiểu câu trả lời ngắn ở lượt sau. Trả lời từ nguồn đã duyệt rồi tiếp tục đúng bước tìm lịch, giữ ngày, dịch vụ, giờ, trần phí và ưu tiên.

**Ca kiểm thử riêng.** Với câu “Tôi cần chuẩn bị gì?”, thử tạo câu hỏi phân biệt giấy tờ và thanh toán. Truyền lại hai chủ đề làm ngữ cảnh mẫu cùng câu “Giấy tờ”. Kiểm tra câu trả lời đúng chủ đề và kèm nguồn.

**Ranh giới phần Hưng.** Xử lý truy xuất và hỏi lại với ngữ cảnh được truyền vào. Giữ nguyên mã quản lý phiên và điều phối hội thoại của Quân.

### 3.7. Kiểm duyệt chéo và quản lý phiên bản

**Giới hạn của bộ 320 câu ý định.** `services/ai/training/prepare.py` từ chối mọi nguồn bắt đầu bằng `ai_` khi chạy chính thức, kể cả bản nháp đã được người rà soát. Theo `services/ai/data/README.md`, giữ nguyên nguồn thật. Không đổi nhãn nguồn để vượt kiểm tra. Quy tắc này được xác minh cho dữ liệu ý định.

**Quy trình đề xuất.** Kiểm tra mã, nhãn, số lượng, câu trùng và biến thể khác dấu. Hưng rà nghĩa, họ câu và độ tự nhiên trong bản Quân. Ghi nhận xét theo mã mẫu, phiên bản, lý do và trạng thái duyệt riêng. Huy rà bản Hưng. Tách kết quả thử nghiệm trên bản nháp khỏi kết quả chính thức.

**Hưng chọn hoàn thành bản nháp và kiểm duyệt trước.** Giữ nguồn `ai_draft_hung`, bàn giao kèm hồ sơ rà soát. Quyết định nguồn cho dữ liệu ý định chính thức để lại buổi họp nhóm. Không sửa `prepare.py` hoặc tổ chức thu thập thêm 320 câu trong phần cá nhân.

<a id="giai-doan-4"></a>

## Giai đoạn 4 · PostgreSQL trên Neon và Alembic

Xem [thiết kế 3NF của năm bảng](HUNG_DB_3NF.md) để đối chiếu từ điển dữ liệu, khóa ứng viên, phụ thuộc hàm và các ca kiểm thử trước khi viết migration.

### 4.1. Chuỗi migration và quan hệ giữa các bảng

Theo `services/ai/alembic/versions/README.md`, thêm `002_content` sau đầu hiện hành. Với mã đang xem, chuỗi là `001 → 001a → 003_models → 002_content`. Kiểm tra lại đầu chuỗi khi triển khai. Giữ lịch sử cũ và kiểm tra đủ 14 bảng nghiệp vụ sau khi nâng cấp.

#### Kết nối và phân quyền trên Neon

- Ứng dụng dùng `DATABASE_URL` qua pooler. Alembic dùng `DATABASE_URL_UNPOOLED` trực tiếp khi chạy migration ngoài tiến trình phục vụ. Cả hai bật TLS. Tách quyền ứng dụng và quyền đổi lược đồ.
- Kiểm thử bảng của Hưng dùng `AI_TEST_DATABASE_URL` trực tiếp qua TLS tới Neon test, với schema riêng. Kiểm tra quyền và `search_path` cho `btree_gist` trước khi thử ràng buộc chồng lấn.
- Không truyền URL migration cho Web hay FastAPI. Không tự chạy migration lúc khởi động. Không đưa chuỗi kết nối, token hoặc dữ liệu bệnh nhân vào Git, nhật ký hay minh chứng.

#### Quan hệ dữ liệu

**FAQ.** Đề xuất mỗi `faq_entries` giữ một chủ đề ổn định. `faq_versions` lưu từng bản nội dung, nguồn, cơ sở, trạng thái duyệt và thời hạn. `faq_variants` gắn với đúng phiên bản để tránh tái sử dụng cách hỏi đã lỗi thời. Loại truy vấn hiệu chỉnh và kiểm thử khỏi các biến thể lập chỉ mục.

**Phản hồi.** `chat_feedback` tham chiếu `chat_messages.message_id`. Kiểm tra chủ sở hữu qua `chat_sessions`. `feedback_reviews` gắn quyết định duyệt với phản hồi cụ thể. Giữ riêng hai quyền xem xét và huấn luyện. `app/schemas.py` yêu cầu quyền xem xét nếu có nội dung sửa hoặc cho phép huấn luyện. Thống nhất cách phân biệt gửi lại phản hồi với thay đổi quyền khi API chưa có mã yêu cầu.

**Hưng chọn lưu lịch sử phản hồi.** Một tin nhắn có nhiều phiên bản phản hồi. Khi người dùng thay đổi đánh giá hoặc quyền dùng mẫu, tạo bản mới. Xét bản mới nhất trước khi kiểm tra quyền, trạng thái duyệt và khử định danh. Nếu bản mới không cho huấn luyện, loại cả chuỗi khỏi các lần xuất tiếp theo. Không tự kế thừa quyết định duyệt cũ.

**Ca kiểm thử.** Bản 1 đã duyệt và cho học. Bản 2 rút quyền. Lần xuất kế tiếp phải có 0 mẫu từ tin này và lịch sử vẫn truy được. Phân biệt gửi lại do lỗi mạng với thay đổi thực sự. Cần bàn với nhóm về nhận diện yêu cầu gửi trùng vì `Feedback` hiện chưa có mã yêu cầu.

### 4.2. Ba bảng FAQ

**Đề xuất trường dữ liệu.** `faq_entries` lưu ID, mã FAQ duy nhất, nhóm chủ đề và ngày tạo. `faq_versions` lưu ID phiên bản, liên kết chủ đề, số phiên bản, câu hỏi chuẩn, câu trả lời, nguồn, mã cơ sở, trạng thái, người duyệt, thời điểm duyệt và khoảng hiệu lực. `faq_variants` lưu ID, liên kết phiên bản và cách hỏi tương đương được phép lập chỉ mục.

**Phân biệt phiên bản.** `model_versions.faq_version` trong `003_models.py` là mã bộ FAQ gắn với bản phát hành. Đề xuất ghi danh sách ID phiên bản từng mục vào tệp mô tả chỉ mục của bộ đó. Luôn đối chiếu trạng thái hiện tại trên Neon trước khi dùng.

**Hưng chọn duyệt trước và tự chuyển phiên bản.** Chuẩn bị sẵn cả hai bản trong chỉ mục. Mỗi lượt tra mới chỉ dùng bản đã duyệt, đúng cơ sở, chưa bị thu hồi và nằm trong khoảng `[valid_from, valid_to)`. `valid_to` trống nghĩa là chưa có hạn kết thúc. Ngăn hai khoảng đã duyệt chồng nhau cho cùng FAQ tại cùng cơ sở.

**Ca nghiệm thu.** Kiểm tra ngay trước, đúng lúc và sau thời điểm chuyển theo giờ Việt Nam. Tại mốc chuyển, bản cũ hết hạn và bản mới đủ điều kiện. Nếu chỉ mục thiếu bản mới, loại bản cũ, báo chưa tra được khi câu hỏi cần nội dung đó và ghi nhận lệch phiên bản. Thử thêm thu hồi sớm và hai lượt duyệt đồng thời.

### 4.3. Phản hồi và lịch sử duyệt

**Đề xuất cho `chat_feedback`.** Mỗi bản ghi có `feedback_id`, `message_id`, `revision`, `rating`, `correction`, `consent_to_review`, `consent_to_train` và `created_at`. Cặp mã tin và số phiên bản là duy nhất. Xác minh `chat_sessions.owner_id` từ tin nhắn. Không lưu lặp thông tin tài khoản trong góp ý.

**Đề xuất cho `feedback_reviews`.** Mỗi lần duyệt có mã riêng, mã phiên bản phản hồi, người duyệt, quyết định, lý do và thời điểm. Chỉ hiển thị nội dung đã lọc khi còn quyền rà soát. Khi xuất, xét quyết định mới nhất của phiên bản phản hồi hiện hành. Chỉ xuất mẫu đủ quyền, đã duyệt và đã khử định danh.

**Hưng chọn xóa toàn bộ phản hồi và lịch sử duyệt khi xóa tin nhắn.** Đặt `ON DELETE CASCADE` từ `chat_messages` sang `chat_feedback` và tiếp đến `feedback_reviews`. Xóa phiên cũng đi qua chuỗi này. Hết hạn phiên không kích hoạt xóa. Phạm vi là các bản ghi liên kết trong cơ sở dữ liệu, không tự động xóa tệp đã xuất trước đó.

**Thử trên Neon test.** Tạo hai tin nhắn có nhiều phiên bản phản hồi và nhiều lần duyệt. Xóa một tin rồi xác nhận không còn bản ghi liên quan, tin còn lại vẫn nguyên vẹn. Kiểm tra riêng khi hết hạn và khi xóa phiên.

### 4.4. Ràng buộc và chỉ mục đề xuất

**FAQ.** Mã FAQ duy nhất, số phiên bản dương và duy nhất theo chủ đề. `valid_to` phải trống hoặc sau `valid_from`. Dùng [ràng buộc loại trừ PostgreSQL](https://www.postgresql.org/docs/18/rangetypes.html#RANGETYPES-CONSTRAINT) cho các bản `APPROVED` cùng FAQ và cơ sở có khoảng hiệu lực giao nhau. [Neon hỗ trợ btree_gist](https://neon.com/docs/extensions/pg-extensions). Cần kiểm tra quyền và khả năng truy cập tiện ích trong schema thử trước khi chạy migration.

**Phản hồi.** Bảo đảm `UNIQUE(message_id, revision)`, số phiên bản dương và quyền sử dụng hợp lệ. Dùng chỉ mục của ràng buộc duy nhất để tìm bản mới nhất. Đề xuất thêm chỉ mục theo phiên bản FAQ cho biến thể và theo mã phản hồi cùng thứ tự duyệt cho lịch sử.

**Hưng chọn tự động kết thúc hiệu lực bản cũ.** Khi duyệt bản kế tiếp có thời điểm bắt đầu muộn hơn, khóa chủ đề FAQ, đọc lại lịch hiệu lực của cùng cơ sở và đặt `valid_to` của bản đang mở bằng `valid_from` của bản mới trong cùng giao dịch. Nếu có bản khác đã lên lịch gây xung đột, từ chối và hoàn tác toàn bộ. Giữ nguyên các khoảng đã kết thúc và không kéo dài bản đã hết hạn.

**Thu hồi bản sắp áp dụng.** Hưng chọn giữ nguyên ngày kết thúc của bản cũ. Cảnh báo người duyệt về thời điểm bắt đầu khoảng trống và yêu cầu xác nhận trước khi gia hạn hoặc duyệt bản thay thế. Nếu đến hạn vẫn thiếu bản hợp lệ, trả `NO_MATCH` cho câu hỏi đó. Không tự kích hoạt lại nội dung cũ khi khôi phục ứng dụng.

### 4.5. Migration và khôi phục

**Đề xuất.** `002_content` tạo năm bảng theo thứ tự phụ thuộc. Khi hạ lược đồ về `003_models`, gỡ `feedback_reviews` trước `chat_feedback`, gỡ `faq_variants` trước `faq_versions` và `faq_entries`. Thao tác này làm mất dữ liệu trong năm bảng. Giữ nguyên chín bảng trước đó và tiện ích dùng chung. Khi chỉ quay lại bản ứng dụng, giữ nguyên các bảng, nạp chỉ mục tương thích và tiếp tục kiểm tra quyền sử dụng trên Neon.

**Kiểm chứng trên Neon test.** Dùng kết nối của schema riêng như `tests/test_migration.py`. Thử nâng từ `003_models`, hạ về đúng mốc này và nâng lại. Đối chiếu dữ liệu mẫu của nhóm chat và mô hình trước và sau. Chạy thêm kiểm thử chuỗi hiện có từ `001a` đến `head` và về `base` trong schema thử riêng.

**Đề xuất tách nhập dữ liệu khỏi migration.** Chỉ tạo lược đồ trong `002_content`. Nhập bộ FAQ đã duyệt bằng bước riêng, kiểm tra mã và phiên bản. Nhập lại cùng nội dung không tạo bản trùng. Không dùng tệp cũ để ghi đè quyết định thu hồi hoặc thay đổi thời hạn trên Neon.

**Hưng chọn hoàn tác toàn bộ đợt nhập khi có xung đột.** Kiểm tra tệp đầu vào trước, thực hiện toàn bộ thay đổi trong một giao dịch và kiểm tra lại phiên bản khi ghi. Nếu cùng mã FAQ và số phiên bản nhưng nội dung khác, báo mã và dòng lỗi, hủy toàn bộ thay đổi. Giữ nguyên chỉ mục đang phục vụ. Chỉ tạo chỉ mục ứng viên sau khi giao dịch thành công.

### 4.6. Kiểm thử trên Neon test

- **Nhập dữ liệu.** Đối chiếu bản ghi trước và sau khi mục thứ 48 xung đột. Thử riêng lỗi giữa lúc ghi sau khi một số mục đã được thêm. Kiểm tra lại qua kết nối khác để xác nhận không có bản ghi dở dang, trạng thái duyệt giữ nguyên và chỉ mục cũ vẫn hoạt động. Nhập lại tệp hợp lệ hai lần phải cho cùng kết quả.
- **Hiệu lực.** Dùng hai giao dịch cùng duyệt các khoảng chồng nhau. Xác nhận không thể có hai bản cùng hiệu lực. Thử mốc chuyển, thu hồi sớm, khôi phục và thiếu bản mới trong chỉ mục.
- **Phản hồi.** Kiểm tra quyền, thứ tự phiên bản, rút quyền sau duyệt và xóa liên hoàn. Không xuất mẫu từ phiên bản cũ.
- **Cách ly.** Xác minh schema tạm và khả năng truy cập `btree_gist` với `search_path` của `isolated_db`. Ghi riêng ca đạt, lỗi và bỏ qua. Chỉ thực hiện khi triển khai.

<a id="giai-doan-5"></a>

## Giai đoạn 5 · Truy xuất và đánh giá FAQ

### 5.1. Chọn nội dung lập chỉ mục

**Theo phân công.** So sánh trên cùng 48 FAQ đã duyệt trong `data/faq.json` và 96 truy vấn độc lập. Hưng chọn thêm 60 truy vấn hiệu chỉnh, lưu tách biệt. Không đưa hai tập này vào chỉ mục. Không bổ sung bộ 144 biến thể. `faq_variants` vẫn thuộc lược đồ đã phân công.

**Phân biệt yêu cầu và phần đã chọn thêm.** BM25 và MiniLM là hai phương pháp trong tài liệu. Hybrid RRF là phép thử bổ sung Hưng đã chọn. Ghi kết quả riêng và giữ nguyên hai phép đo bắt buộc.

### 5.2–5.4. So sánh ba phương pháp

`training/index_faq.py` tạo hai chỉ mục từ cùng nội dung đã duyệt. BM25 xếp hạng theo từ khóa, MiniLM dùng cosine trên vector L2. Hybrid dùng RRF theo thứ hạng từng mã FAQ trong hai danh sách. Mỗi mã chỉ có một vị trí trong kết quả cuối. Loại bản sai cơ sở, chưa đến hạn, hết hạn hoặc đã thu hồi trước khi xếp hạng.

### 5.5–5.6. Quyết định trả lời và xử lý câu dài

Hiệu chỉnh ngưỡng riêng cho từng phương pháp trên 60 truy vấn. Xem xét điểm đầu và khoảng cách với kết quả kế tiếp. Đủ căn cứ thì trả lời kèm nguồn. Nhiều chủ đề hợp lý thì hỏi lại. Không có nguồn phù hợp thì báo thiếu căn cứ. Phân biệt với lỗi kết nối. Với câu dài, áp dụng chia đoạn ở mục 2.2 và kiểm thử việc giữ điều kiện theo mục 3.6.

### 5.7–5.8. Đo và chọn cấu hình

`training/eval_faq.py` so sánh trên cùng tập hiệu chỉnh. Loại cấu hình trả nội dung không hợp lệ. Đối chiếu Recall@3, MRR, độ trễ và các lỗi hỏi lại. Ghi rõ lý do chọn, khóa tham số và phiên bản trước khi đo 96 câu kiểm thử. Không chỉnh theo kết quả kiểm thử. Lưu bảng kết quả từng phương pháp, ví dụ xếp hạng khác nhau và nhận xét về hạn chế của dữ liệu.

**Điều kiện bàn giao.** `tests/test_faq.py` kiểm tra nguồn, hiệu lực, sai cơ sở, hỏi chen, tình huống thiếu căn cứ và lỗi encoder. Chứng minh chỉ mục không chứa truy vấn đánh giá. Khi dữ liệu chưa duyệt, chỉ báo cáo kết quả thử trên bản nháp.

<a id="giai-doan-6"></a>

## Giai đoạn 6 · Identity, phản hồi, giải thích và Envoy

### 6.1. Xác thực qua Identity

Trong `app/api/auth.py`, gọi IA-010 `GET /api/v1/auth/session` với Bearer token. Đọc `data.userId`, `actorType`, `capabilities` và `expiresAt` từ phản hồi đã xác minh. Cung cấp `verify_patient` trả UUID cho chat và `verify_actor` cho API quản trị. Chỉ bệnh nhân dùng chat. Chỉ `STAFF` có `ADMIN` đọc danh sách mô hình. Không lấy danh tính từ nội dung tin hoặc header tự khai.

`tests/test_auth.py` kiểm tra token thiếu, sai hoặc hết hạn (401), vai trò không phù hợp (403) và nguồn xác thực gián đoạn (503). Thử adapter với phản hồi Identity mô phỏng, rồi xác minh lại với dịch vụ thật sau khi ghép.

**Phân công kiểm tra sẵn sàng.** Hưng cung cấp `verify_actor` cho `create_app`, `verify_patient` cho chat và kiểm tra các phụ thuộc thuộc phần mình. Hưng cùng Quân ghép `readiness`. Huy phụ trách `main.py` và cấu hình ứng dụng. Kiểm tra `GET /ai/health` trả 503 `AI_NOT_READY` khi thiếu phụ thuộc bắt buộc và 200 khi sẵn sàng.

### 6.2. Góp ý và duyệt mẫu

`app/api/feedback.py` và `app/db/feedback.py` kiểm tra chủ tin, quyền và nội dung theo `app/schemas.py`. `POST /chat/feedback` trả 201 với `RECORDED` hoặc `PENDING_REVIEW`. Kiểm tra tin sai chủ, nội dung sửa quá 500 ký tự, thiếu quyền xem xét và việc rút quyền. Áp dụng lịch sử ở mục 4.3.

`training/review_feedback.py` chỉ hiển thị nội dung đã lọc theo quyền. Ghi quyết định và lý do. Chỉ xuất mẫu mới nhất được phép học, đã khử định danh, đã duyệt và không trùng họ kiểm thử. Bàn giao ví dụ chứng minh góp ý được xem xét nhưng không được học bị loại khỏi bản xuất.

**Phạm vi duyệt nội bộ.** Script của Hưng cần thể hiện nội dung đã lọc, nhãn dự đoán, nhãn sửa, nguồn, trạng thái đồng ý và lý do duyệt hoặc loại. Không tự động học từ lượt thích hoặc báo sai. Mục 09 của tài liệu kiến trúc mô tả màn hình duyệt. Để nhóm chốt người phụ trách giao diện đó, chưa mở rộng phạm vi Web của Hưng.

### 6.3. Giải thích lịch

`app/response/templates.py` dùng dữ liệu đã xác minh và tiêu chí thực tế từ `app/reco/explanation.py`. Giữ nguyên thứ tự thẻ của Quân. Nêu giờ, bác sĩ, cơ sở, giá tham khảo, nguồn và nhãn “Chưa giữ chỗ”. Hỏi rõ khi chưa xác định được thẻ. Kiểm tra trường hợp bỏ trần phí và yêu cầu giải thích theo thứ tự.

### 6.4. Định tuyến

Trong `envoy/envoy.yaml`, khai báo cụm `ai_service` và ba tuyến POST trước tuyến 404. Giữ JWT, đổi tiền tố `/api/v1/chat/` thành `/chat/` cho `sessions`, `sessions/{id}/messages` và `feedback`. Kiểm tra tuyến hợp lệ, sai phương thức và thiếu token. Không công khai `/ai/health` hoặc `/admin/models` qua tuyến bệnh nhân.

<a id="giai-doan-7"></a>

## Giai đoạn 7 · ChatWidget trên Web bệnh nhân

### 7.1. Hợp đồng và trạng thái

Trong `apps/web/src/features/chat/`, `api.ts` và `types.ts` dùng `WebRuntime` và transport có sẵn theo `contracts/http/ai.openapi.json`. Không tự quản lý token. `useChat.ts` và `ChatWidget.tsx` tạo phiên ở `context_version = 0`, gửi `text`, `locale`, `request_id` và phiên bản mới nhất. Chỉ thêm `suggestion_id` khi chọn thẻ.

Gửi lại cùng tin giữ mã cũ. Bỏ phản hồi muộn, xóa trạng thái khi đăng xuất hoặc đổi tài khoản. Không áp dụng thẻ cũ sau xung đột 409. Khi nhận diện được lỗi nguồn FAQ, hiện “Tra lại” theo mục 1.5. Giữ lối tìm lịch thủ công khi dịch vụ dừng.

### 7.2. Thẻ, góp ý và chuyển trang

`SlotCard.tsx`, `Feedback.tsx` và `chat.css` hiển thị tối đa ba thẻ, góp ý gắn với đúng `message_id` và hai quyền riêng biệt. `index.ts` xuất `ChatWidget` và kiểu `Handoff`. Chỉ gọi `onHandoff` sau khi dịch vụ kiểm tra lại và trả `HANDOFF` với đúng một thẻ. Không gọi `createHold`.

Bàn giao cho Quân mã khoa, dịch vụ, bác sĩ, lịch và ngày từ `start_at` theo giờ Việt Nam. Quân gắn widget cho `PATIENT` trong `App.tsx` và mở bước 2 của `AvailableSlots.tsx`. Hưng kiểm thử callback bằng dữ liệu mẫu, không sửa hai tệp này.

### 7.3. Nghiệm thu riêng

`apps/web/tests/hung-ai-chat.test.tsx` thử gửi lại, đổi phiên, đổi tài khoản, phản hồi muộn, lỗi mạng, thẻ hết hiệu lực, thay đổi giá và quyền góp ý. Kiểm tra callback chỉ chạy một lần với thẻ hợp lệ, không chạy khi thiếu xác nhận hoặc chọn nhầm phiên.

<a id="giai-doan-8"></a>

## Giai đoạn 8 · Kiểm thử và bàn giao

### 8.1. Trước buổi họp

Chạy kiểm thử Python và Web của Hưng, migration trong schema riêng trên Neon test và đối chiếu mẫu trong `contracts/http/ai-examples/`. Ghi mã nguồn, phiên bản dữ liệu, cấu hình, lệnh chạy, số ca đạt, lỗi và bỏ qua. Đánh dấu riêng từng phụ thuộc thật hoặc mô phỏng. Chưa có đủ bằng chứng thì giữ trạng thái chưa kiểm chứng.

#### Checklist lệnh kiểm tra

- [ ] Trong `services/ai/`, kiểm tra `python -m alembic heads` và `python -m alembic history`. Xác nhận chỉ có một đầu chuỗi và đúng quan hệ phiên bản.
- [ ] Trong `services/ai/`, chạy `python -m pytest tests` để đối chiếu bộ kiểm thử của nhóm. Ghi rõ ca bị bỏ qua. Các ca database của Hưng chỉ nghiệm thu trên Neon test theo mục 4.1. Không dùng kết quả mô phỏng hay SQLite thay cho Neon.
- [ ] Trong `apps/web/`, chạy `npm test` và `npm run build`. Đối chiếu `tests/hung-ai-chat.test.tsx` với các ca ở mục 7.3.
- [ ] Từ gốc repo, chạy `docker compose -f infra/compose/compose.yaml config`. Chỉ ghi kết quả kiểm tra, không lưu đầu ra chứa biến kết nối.

Lưu mã ca, đầu vào đã khử định danh, trạng thái và kết quả mong đợi, kết quả thực tế, phiên bản mã và dữ liệu, cấu hình máy và người xử lý lỗi.

**Mốc bàn giao.** Kiểm tra đủ gói mẫu sớm, PR 03 và PR 06 theo thứ tự đầu tài liệu. Tách hồ sơ rà dữ liệu khỏi mã và kết quả đo. Hưng không tự sửa phần việc của Huy hoặc Quân.

### 8.2. Sau buổi họp và ghép mã

Quân kiểm tra toàn luồng. Hưng cùng Quân thử phiên sai chủ, thẻ cũ, đổi tài khoản, mất kết nối, giao dịch gửi trùng và chuyển trang. Thử khôi phục V1 với FAQ tương thích. Chặn phát hành khi lộ phiên, tự đặt lịch hoặc trả thẻ sai điều kiện.

#### Kịch bản xuyên suốt bắt buộc

Dùng dữ liệu mô phỏng cố định trong `services/ai/tests/README.md`. Chọn sẵn dịch vụ và ngày. A lúc 17:00 giá 280.000 đồng, B lúc 17:15 giá 300.000 đồng, C lúc 17:30 giá 280.000 đồng và D lúc 18:00 giá 250.000 đồng. Khi chạy thật, tra giá hiệu lực từ Catalog thay cho các giá minh họa.

1. “Sau 17 giờ, dưới 300 nghìn, ưu tiên sớm” phải loại A và B, trả C rồi D, cả hai đều “Chưa giữ chỗ”.
2. “Cần mang giấy tờ gì?” phải trả FAQ còn hiệu lực kèm nguồn. Giữ nguyên ngày, dịch vụ, giờ, trần phí và ưu tiên.
3. “Bỏ giới hạn phí đi” phải bỏ đúng trần phí và toán tử, giữ điều kiện sau 17 giờ, trả B, C, D. Thẻ cũ hết hiệu lực.
4. “Vì sao chọn giờ này?” phải giải thích B lúc 17:15 là giờ sớm nhất phù hợp nếu xác định được thẻ. Nếu chưa rõ, hỏi lại.
5. “Chọn lịch thứ hai” phải chọn C lúc 17:30 từ danh sách mới. Kiểm tra lại phiên, giá và chỗ trước khi mở bước 2. Không gọi `createHold`. Thử riêng thẻ cũ, giá đổi và hết chỗ. Không chuyển trang và yêu cầu chọn lại.
6. Báo sai, chỉ cho phép xem xét. Góp ý phải gắn đúng tin nhắn và bị loại khỏi bản xuất huấn luyện.

#### Mục tiêu toàn dịch vụ

Đối chiếu mục tiêu nhóm trong `services/ai/docs/NGHIEM_THU.md` với kết quả thật. Macro-F1 ý định ít nhất 0,85, hoàn thành ít nhất 80/100 hội thoại, đúng 10/10 ca ngoài phạm vi, không có thẻ sai điều kiện, p95 API tối đa 2 giây. Báo cáo riêng RAM đỉnh toàn dịch vụ để ước tính tài nguyên. Không suy từ kết quả riêng encoder.

Đo tại API sau 20 lượt làm nóng, lấy giá trị thứ 190 của 200 thời gian phản hồi tuần tự đã sắp tăng, gồm cả thời gian chờ lượt lỗi. Đo RAM đỉnh toàn tiến trình có encoder và chỉ mục. Tách thời gian Neon và API nghiệp vụ. Quân đối chiếu trạng thái qua từng lượt, kể cả khi hỏi chen.

### 8.3. Thử nghiệm trải nghiệm do Hưng phụ trách

**H3 do Hưng phụ trách.** Chuẩn bị hai nhiệm vụ A/B tương đương với dữ liệu lịch cố định. Sau tích hợp, thử với 12 sinh viên ngoài nhóm, 6 người bắt đầu bằng Web và 6 người bắt đầu bằng chat. Trong mỗi nhóm chia đều thứ tự A/B. Giới hạn 3 phút mỗi lượt.

**Thống nhất cách đo trước khi thử.** Mục 08 của tài liệu kiến trúc đo đến lúc chọn lịch hợp lệ. `NGHIEM_THU.md` đo đến khi mở đúng màn hình xác nhận. Ghi cả hai mốc tính từ khi nhận nhiệm vụ, chốt trước mốc chính và áp dụng giống nhau cho Web và chat. Ghi riêng trường hợp cần trợ giúp.

**Phân biệt với H1.** Theo `services/ai/data/README.md`, Huy đánh giá ý định với 64 câu do 8 người ngoài nhóm viết. Dòng H3 trong `NGHIEM_THU.md` cũng nhắc 64 câu. Nhóm cần xác nhận cách phân công trước khi tuyển người. Không tự tính các câu đã dùng cho H1 thành kết quả trải nghiệm H3.

Ghi tỷ lệ thành công trên mọi lượt, số lần sửa, chọn nhầm và bỏ cuộc. Với người hoàn thành cả hai đề, lấy trung vị các chênh lệch thời gian chat trừ Web. Chỉ kết luận ủng hộ H3 nếu trung vị âm và tỷ lệ thành công của chat không thấp hơn Web. Báo cáo giới hạn mẫu, lỗi FAQ và các trường hợp không đủ quyền sử dụng dữ liệu.

### 8.4. Một vòng cải thiện FAQ từ V1 đến V2

1. Hưng kiểm tra phiên bản phản hồi mới nhất, quyền xem xét và huấn luyện. Khử định danh, duyệt nhãn và loại mẫu trùng họ kiểm thử trước khi xuất. Ghi nguồn và lý do duyệt hoặc loại.
2. Xác định bước sai trên dữ liệu phát triển. Hưng xử lý nội dung, hiệu lực, chỉ mục hoặc truy xuất FAQ. Chuyển lỗi nhận diện và lọc cho Huy, lỗi trạng thái và xếp hạng cho Quân.
3. Tạo bản FAQ và chỉ mục ứng viên V2, ghi thay đổi cùng cấu hình và ngưỡng. Giữ V1 để khôi phục. Chạy hồi quy các ca đã sửa. Không dùng chính các ca này để kết luận V2 tốt hơn.
4. Quân giữ cùng 100 ca độc lập đã khóa và dữ liệu lịch cố định. Hưng đối chiếu lỗi FAQ, Recall@3, MRR và thời gian trên dữ liệu độc lập. Huy ghép kết quả toàn dịch vụ theo mã ca. Chỉ dùng lại tập 96 truy vấn để kết luận nếu chưa dùng nó để sửa hoặc chọn cấu hình.

Từ `services/ai/`, Huy chạy `python -m training.compare_releases artifacts/V1.json artifacts/V2.json --out artifacts/doi-chieu.md` theo `services/ai/docs/NGHIEM_THU.md`. Ghi số ca chỉ mỗi bên đạt và lỗi an toàn phát sinh.

**Điều kiện xem xét V2.** Hai lần đo phải độc lập và cùng bộ chuẩn. Số hội thoại hoàn thành phải tăng, V2 đạt mọi ngưỡng toàn dịch vụ và không phát sinh lỗi an toàn. Nếu chưa đủ bằng chứng, giữ V1. Kiểm tra khôi phục luật, mô hình, encoder và chỉ mục FAQ tương thích mà vẫn tôn trọng trạng thái thu hồi trên Neon.

### 8.5. Tiêu chí hoàn thành cá nhân

- Mỗi phần có cách chạy lại, kết quả mong đợi, ca lỗi và bằng chứng kiểm thử. Ghi riêng các phụ thuộc chưa kiểm chứng với dịch vụ thật.
- Chuẩn bị danh sách nội dung cần họp, kèm ví dụ đầu vào và đầu ra để Huy và Quân đối chiếu.

<a id="hop-nhom"></a>

## Để lại cho buổi họp ba người

- **Nguy cơ chọn nhầm lịch khi nhắn tin.** Xem [kết quả thử M0 với ba thẻ](../data/drafts/hung/README.md#chon-the). “Ko chọn lịch thứ hai” dẫn đến thẻ 2, “Chọn lịch cho ba” dẫn đến thẻ 3. Cùng Huy và Quân chốt cách nhận diện phủ định viết tắt, phân biệt người thân với số thứ tự và khi nào phải hỏi lại trước khi chuyển sang đặt lịch.
- **Dữ liệu.** Thống nhất nguồn câu ý định chính thức, phân bổ 100 hội thoại và bộ độc lập dùng so sánh. Chốt đối tượng H1, H3 và mốc đo thời gian trước khi thử.
- **Giao tiếp giữa các thành phần.** Huy giữ OpenAPI, `app/schemas.py`, `app/main.py` và Compose. Quân giữ phiên, điều phối và chuyển trang. Hưng cùng Quân ghép `readiness`, trạng thái FAQ nhiều lượt và `onHandoff`. Cả nhóm chốt cách phân biệt lỗi nguồn, câu cần hỏi lại và yêu cầu gửi trùng.
- **Phạm vi và nghiệp vụ.** Thống nhất xử lý giá thiếu, cơ sở áp dụng, múi giờ Việt Nam, thời hạn thẻ, người phụ trách màn hình duyệt và thời điểm tích hợp dịch vụ thật.

### Tạm hoãn riêng

Hưng sẽ quay lại phần chuẩn bị bảo vệ đồ án sau.

<a id="tai-lieu"></a>

## Tài liệu đối chiếu

- [`services/ai/docs/HQH_Care_AI_Phan_cong_cuoi_ky.docx`](HQH_Care_AI_Phan_cong_cuoi_ky.docx) · Trang phân công Hưng, mốc bàn giao, PR 03 và PR 06, kiểm thử và cải thiện.
- [`services/ai/docs/HQH_Care_AI_Kien_truc.docx`](HQH_Care_AI_Kien_truc.docx) · Mục 04 và 06–10 về FAQ, API, dữ liệu, đo lường, phản hồi và ca xuyên suốt.
- [`services/ai/docs/README.md`](README.md) và [`services/ai/docs/NGHIEM_THU.md`](NGHIEM_THU.md) · Quyền sở hữu, kiểm thử tích hợp, H3 và V1/V2.
- [`services/ai/data/README.md`](../data/README.md), [`services/ai/training/README.md`](../training/README.md) và [`services/ai/tests/README.md`](../tests/README.md) · Phân bổ dữ liệu, tính độc lập và kịch bản mẫu.
- [`services/ai/app/api/README.md`](../app/api/README.md), [`services/ai/alembic/versions/README.md`](../alembic/versions/README.md) và [`apps/web/src/features/chat/README.md`](../../../apps/web/src/features/chat/README.md) · Xác thực, trạng thái sẵn sàng, migration và bàn giao Web.
- [`contracts/http/ai.openapi.json`](../../../contracts/http/ai.openapi.json), [`contracts/http/identity.openapi.json`](../../../contracts/http/identity.openapi.json) và [`contracts/http/ai-examples/README.md`](../../../contracts/http/ai-examples/README.md) · Hợp đồng và ví dụ.
