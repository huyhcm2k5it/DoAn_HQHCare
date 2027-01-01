# Huấn luyện và đánh giá ngoại tuyến

## Bộ ý định đã chốt

Huy đã duyệt [bản v1](../data/intents/v1/) cho thí nghiệm ý định của nhóm. Chạy `python -m training.intent_v1 --team` để khôi phục 672 / 144 / 144 câu. Các lệnh huấn luyện chế độ nhóm đọc `artifacts/team/`. Không dùng cờ `--intent-v1` hoặc `--demo` khi huấn luyện bản nhóm. Nhóm đã [khóa M3 và chấm 144 câu kiểm tra](../docs/results/intent-v1/). Giữ nguyên bản khóa và các tệp đã dùng để chấm. Khi thử thay đổi mới, làm việc trên bản sao, chỉ hiệu chỉnh bằng tập huấn luyện và tập hiệu chỉnh.

## Đánh giá sau khi khóa lựa chọn

Trên v1, M3 đạt Macro-F1 trực tiếp 86,75% và sau hỏi lại 84,33%. [Kiểm tra báo cáo từ ma trận nhầm lẫn](../docs/results/intent-v1/#đối-chiếu-kết-quả) nếu máy chưa có mô hình.

Để chạy lại từ mô hình, cần bản `artifacts/team/` đã được duyệt và khóa bằng `training.lock_intent`, gồm cả thư mục `tuned/` và trọng số MiniLM đúng revision trên máy. [Công cụ đánh giá](evaluate_locked.py) xác minh lựa chọn, phiên bản MiniLM, mã kiểm tra tệp và cách chia, rồi chấm M0–M3 trước và sau hỏi lại. Không dùng lệnh này để điều chỉnh mô hình. Chuẩn bị cờ H2 trước khi xem dự đoán.

```powershell
python -m training.evaluate_locked --out artifacts/team/replay.json --annotations docs/results/intent-v1/h2.csv
```

- H1 chưa có dữ liệu độc lập. Khi đã thu đủ, thêm `--external artifacts/h1.csv` và chọn một đường dẫn `--out` mới. H1 dùng CSV `id,text,intent,group_id,source` với 64 họ câu mới, mỗi người ngoài nhóm viết một câu cho mỗi nhãn. Dùng mã ẩn danh cho tám người ở cột `source`.
- H2 dùng CSV `id,no_accents,typo` với đủ 144 ID kiểm tra, hai cờ nhận 0 hoặc 1. Câu có cả hai cờ chỉ tính một lần trong nhóm chung.
- Hai tệp bổ sung là tùy chọn. Báo cáo chỉ lưu số liệu, mã kiểm tra và ID bất đồng, không ghi nội dung câu. Không ghi đè báo cáo cũ.

## Chạy lại PR 2 trên CPU

Từ `services/ai/`, dùng Python 3.13 trong [môi trường ảo](../README.md#chay-fastapi). Nếu đã tạo môi trường từ PR 1, cài lại các thư viện dev để có scikit-learn. Chưa cần tải MiniLM hay kết nối Neon.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m training.prepare --demo
.\.venv\Scripts\python.exe -m training.split --demo
.\.venv\Scripts\python.exe -m training.train_intent --demo
```

Ở chế độ nhóm, thay bước gộp bằng `python -m training.prepare --inputs data/drafts/huy.csv data/drafts/quan/quan.csv data/drafts/hung/intent_examples.csv` trong môi trường đã kích hoạt, sau đó bỏ `--demo` khỏi hai lệnh còn lại. Xem [quy tắc dữ liệu](../data/). Mỗi lần chạy ghi vào `artifacts/demo/` hoặc `artifacts/team/` và thay thế kết quả trước trong cùng chế độ. Lưu riêng các phiên bản cần đối chiếu.

- `split.json` ghi mã mẫu và dấu kiểm tra dữ liệu. Bước huấn luyện kiểm tra SHA-256 của dữ liệu đầu vào, tập học và tập hiệu chỉnh. Không dùng `test.csv` để chấm hay chọn mô hình trong PR 2.
- `M1.joblib` và `M2.joblib` lưu cả bộ biến đổi và bộ phân loại. M0 là luật cố định. Các tệp sinh ra chỉ lưu cục bộ. Dùng lại mô hình do nhóm tự tạo từ nguồn tin cậy.
- `validation.json` ghi phiên bản, mã dữ liệu, điểm và dự đoán theo mã câu trên tập hiệu chỉnh. Khi đổi dữ liệu, cần chạy lại cả ba bước.

### Kết quả chạy thử trên dữ liệu mô phỏng

Toàn bộ 960 câu đều do AI soạn để thử quy trình. Trong đó 320 câu là bản nháp cho Huy và 640 câu là dữ liệu bổ sung tạm thời. Chưa dùng các bản nháp này làm kết quả nghiệm thu. Lần chạy dùng Python 3.13.2, scikit-learn 1.8.0, seed 42, 672 câu học và 144 câu hiệu chỉnh. SHA-256 của CSV sau chuẩn hóa bắt đầu bằng `a31a9c20b868`.

| Cấu hình                                                      | Đúng / 144 | Accuracy | Macro-F1 |
| ------------------------------------------------------------- | ---------: | -------: | -------: |
| M0 · Luật từ khóa                                             |         69 |   47,92% |   0,5528 |
| M1 · TF-IDF từ 1–2, MultinomialNB với α = 1                   |        116 |   80,56% |   0,8080 |
| M2 · TF-IDF từ 1–2 và ký tự 3–5 trong từ, LinearSVC với C = 1 |        118 |   81,94% |   0,8181 |

M0 không khớp luật 48 lần, tính cả 48 vào số câu sai. M2 đúng riêng 8 câu, M1 đúng riêng 6 câu. Chênh lệch ròng chỉ 2 câu. M2 còn nhầm 3 yêu cầu sửa điều kiện thành hỏi giá và 3 câu tìm lịch thành hỏi dịch vụ. M1 và M2 khác cả đặc trưng lẫn thuật toán. Cần phép thử [tách ảnh hưởng của ký tự](../docs/NGHIEM_THU.md) trước khi quy chênh lệch cho n-gram ký tự. Chưa chọn mô hình triển khai.

<a id="pr-3"></a>

## PR 3 · Hiệu chỉnh, so sánh và hỏi lại

Chạy sau hai bước `training.prepare` và `training.split` ở trên. Hai lệnh dưới lưu riêng vào `artifacts/demo/tuned/`. Mở `comparison.html` để xem biểu đồ, bảng hỏi lại và ma trận nhầm lẫn. Khi chạy lại cần tạo báo cáo mới sau mỗi lần huấn luyện.

```powershell
.\.venv\Scripts\python.exe -m training.train_intent --demo --tune
.\.venv\Scripts\python.exe -m training.benchmark --demo --tuned
```

M3 dùng [encoder của Hưng](../app/ml/) với trọng số cố định. Khi đã [chuẩn bị MiniLM](../docs/HUNG_ENCODER.md), truyền thêm `--encoder-version` kèm mã phiên bản thực tế cho cả hai lệnh. Đầu ra của `encode(texts)` phải có một vector 384 chiều cho mỗi câu, giá trị hữu hạn và chuẩn L2 bằng 1. Chỉ huấn luyện LinearSVC, dùng lại cùng ma trận vector cho các giá trị C.

### M3 trên bộ ý định v1

Dùng [lệnh huấn luyện v1](../data/intents/v1/#dùng-chung) để chạy lại trên cùng bản chia. Lưu kết quả cũ trước khi chạy. Cần huấn luyện lại để có M3 mới. Các tệp cũ vẫn gọi hàm ghép chủ đề ở cuối câu. Bản mới đặt chủ đề ở đầu, tách khỏi yêu cầu bằng dấu chấm.

1. [Khôi phục dấu](../app/nlu/accents.py) cho câu ASCII bằng cụm 1–3 từ học từ câu có dấu trong tập train, không dùng nhãn.
2. [Chuẩn hóa ngữ cảnh](../app/nlu/intent_context.py) thay một số giờ, ngày, giá và tên khoa bằng loại thông tin tương ứng. Bộ từ khóa tiếng Việt do nhóm viết có thể bổ sung nhiều chủ đề vào cùng một câu. Ví dụ, “đổi giờ, giữ giá cũ” có các chủ đề “chi phí, thời gian, điều chỉnh”. LinearSVC quyết định nhãn. Bộ trích điều kiện vẫn đọc câu gốc.
3. Mỗi câu đi qua MiniLM một lần. Trừ vector trung bình của tập train, chuẩn hóa L2 lại rồi đưa 384 giá trị vào LinearSVC. Từ điển và vector trung bình được lưu trong pipeline. Không cập nhật trọng số MiniLM.

| M3 trên cùng 144 câu hiệu chỉnh v1 | C    | Đúng | Đúng trên 18 câu ASCII | Macro-F1 | Macro-F1 sau hỏi lại | Hỏi lại câu mơ hồ |
| ----------------------------------- | ---: | ---: | ---------------------: | -------: | -------------------: | ----------------: |
| Trước khi khôi phục dấu             | 0,25 |  108 |                      8 |   0,7396 |               0,7270 |             10/12 |
| Chỉ khôi phục dấu                   |    1 |  115 |                     16 |   0,7981 |               0,7868 |              8/12 |
| Thêm ngữ cảnh và trừ trung bình     |    4 |  123 |                     15 |   0,8563 |               0,8529 |             10/12 |
| Đặt chủ đề ở đầu và chọn C sau hỏi lại | 4 | 124 | 16 | 0,8629 | 0,8734 | 11/12 |

**Bản hiện tại.** Cùng MiniLM và LinearSVC. Khi thử C = 1, 0,25, 4, 2 và 8, C = 8 đạt điểm trực tiếp 0,8630 nhưng chỉ còn 0,8538 sau hỏi lại. C = 4 giữ 0,8734 với ngưỡng 0,06312. Đã thử cả cách đưa ngữ cảnh lên đầu có hoặc không có nhãn chủ đề và cách ghi ở cuối. So sánh nhiều lần trên tập hiệu chỉnh có thể làm kết quả lạc quan. Xem [số liệu API và giới hạn đo](../docs/HUY_AI.md).

`--cache-embeddings` lưu vector theo thứ tự câu đã xử lý, cấu hình, mã encoder, tệp kê trọng số và phiên bản thư viện. Chỉ dùng trên máy huấn luyện với nguồn tin cậy. Thư mục `embedding-cache` chứa vector có thể mang thông tin từ câu gốc, không đưa vào Git hay gói phát hành. Khi thiếu manifest, bỏ cờ này hoặc chuẩn bị lại trọng số. Huấn luyện vẫn học lại từ điển, trung bình và LinearSVC.

**Kiểm tra chéo trên 672 câu học.** Giữ C = 1, chia theo `group_id` bằng `StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=42)`. Học lại từ điển, trung bình và bộ phân loại trong từng lần chia. Macro-F1 tính trên các dự đoán gộp tăng từ 0,7303 khi chỉ khôi phục dấu lên 0,9075 khi thêm ngữ cảnh và trừ trung bình. Bộ từ khóa đã được điều chỉnh sau khi xem lỗi trên tập học. Điểm này dùng để phát triển phương pháp. Phiên bản MiniLM PyTorch là `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`.

**Bản cũ ghép ngữ cảnh cuối câu.** So với bản chỉ khôi phục dấu, số câu đúng tăng ở nhãn vị trí (13 lên 18) và sửa điều kiện (9 lên 12), giảm ở chọn phương án (15 xuống 13) và hỏi dịch vụ (16 xuống 15). Mỗi nhãn có 18 câu. Ngưỡng 0,10174 giúp tránh 11 dự đoán sai và hỏi lại 8 câu vốn đã đúng. Trước khi sửa, M3 hoàn thành 98/100 hội thoại mô phỏng. Nay tầng hội thoại hỏi rõ khi gặp “Bỏ cái đó đi” và “Bỏ điều kiện đó”, giữ nguyên thẻ và điều kiện. M0 và M3 cùng hoàn thành 100/100 ca hồi quy. Kết quả này không chứng minh mô hình thắng bộ luật.

Sau khi huấn luyện v1, chạy `python -m training.eval_conversations --model-dir artifacts/intent-v1 --candidate M3`. Có thể thay M3 bằng M1 hoặc M2. Báo cáo M3 nằm trong `conversations-M3.json` dưới thư mục đã chọn. Các phụ thuộc nghiệp vụ được mô phỏng.

**Đo trên CPU của máy phát triển.** Dùng `python -m training.benchmark --intent-v1 --tuned` với M3 đặt chủ đề ở đầu câu. Lúc đo có tác vụ kiểm thử khác trên cùng máy. Mỗi mô hình chạy trong tiến trình riêng. p95 là trung vị của ba lần đo, mỗi lần làm nóng 20 câu rồi dự đoán 200 câu tuần tự.

| Mô hình | p95 phân loại (ms) | RAM đỉnh tiến trình (MiB) |
| --- | ---: | ---: |
| M0 | 0,536 | 112,2 |
| M1 | 1,426 | 113,6 |
| M2 | 3,451 | 118,6 |
| M3 | 180,240 | 1160,6 |

RAM đỉnh có tính cả bước huấn luyện và nạp lại. Số đo này dùng để ước tính tài nguyên máy. Đã [đo FastAPI cục bộ](../docs/HUY_AI.md). Trước khi phát hành, cần đo lại tiến trình phục vụ với chỉ mục FAQ thật, quyền truy cập và nguồn nghiệp vụ. Không lấy bảng này làm đầu vào cho `training.lock_intent`.

Đã thử nhiều cách chuẩn hóa và tham số trên dữ liệu mô phỏng. Đây là số đo phát triển. Xem riêng [kết quả trên tập kiểm tra v1](../docs/results/intent-v1/).

### 144 câu hiệu chỉnh mô phỏng trước khi hỏi lại trên bộ demo cũ

Các số liệu lịch sử bên dưới dùng bộ dữ liệu và cách chia của PR 2, chọn Macro-F1 trước hỏi lại cao nhất. Hiện tại chọn Macro-F1 sau hỏi lại cao nhất cho từng mô hình. Khi hòa, ưu tiên hỏi lại nhiều câu mơ hồ hơn, rồi xét Macro-F1 trực tiếp, cuối cùng giữ cấu hình thử trước. M1 thử n-gram từ 1–2 và 1 với α lần lượt 1, 0,1, 0,5 và 2. M2 và M3 thử C lần lượt 1, 0,25 và 4. Các điểm dưới đây được tính ngay trên tập dùng để chọn tham số nên có thể lạc quan.

| Mô hình            | Đúng | Accuracy | Macro-P | Macro-R | Macro-F1 |
| ------------------ | ---: | -------: | ------: | ------: | -------: |
| M0                 |   69 |   47,92% |  0,7342 |  0,4792 |   0,5528 |
| M1 · từ 1–2, α = 1 |  116 |   80,56% |  0,8271 |  0,8056 |   0,8080 |
| M2 · C = 4         |  119 |   82,64% |  0,8356 |  0,8264 |   0,8261 |

Trong `validation.json`, mỗi ma trận có 8 hàng nhãn thật và 9 cột dự đoán. Cột cuối `ABSTAIN` ghi các lần không đưa ra nhãn. Tính những lần này vào số câu sai. Macro-P, Macro-R và Macro-F1 lần lượt lấy trung bình Precision, Recall và F1 trên 8 nhãn. M2 nhận ra 12/18 câu sửa điều kiện và 13/18 câu tìm lịch. Cần rà lỗi ở cả hai nhóm.

**Kiểm tra riêng tác dụng của ký tự.** Cùng LinearSVC, C = 4, Macro-F1 khi chỉ dùng từ là 0,8340 và khi thêm ký tự là 0,8261. Đây là phép thử bổ sung, không đổi danh sách M0–M3. Kết quả [H2 trên v1](../docs/results/intent-v1/) cho thấy M2 đúng thêm một câu thiếu dấu so với M1. Chưa có mẫu lỗi gõ được đánh dấu.

### Khi nào nên hỏi lại

Chọn ngưỡng riêng theo [điểm tin cậy của từng mô hình](../app/nlu/#bàn-giao-cho-fsm). Hỏi lại khi điểm nhỏ hơn hoặc bằng ngưỡng. Dùng thêm [12 câu mơ hồ do AI soạn](tuning.py) chỉ để hiệu chỉnh. Thử ngưỡng 0 và từng điểm quan sát được trên các câu mơ hồ. Ưu tiên hỏi lại được nhiều câu mơ hồ nhất với Macro-F1 trên 144 câu giảm tối đa 0,02 so với ngưỡng 0. Nếu hòa thì chọn Macro-F1 cao hơn rồi ngưỡng thấp hơn. Mức 0,02 là lựa chọn thử nghiệm của PR này, cần kiểm chứng trên dữ liệu nhóm.

| Mô hình | Ngưỡng gần đúng | Hỏi lại câu mơ hồ | Tránh dự đoán sai | Hỏi thừa | Đúng / 144 | Macro-F1 |
| ------- | --------------: | ----------------: | ----------------: | -------: | ---------: | -------: |
| M1      |         0,02466 |              6/12 |                 9 |       10 |        106 |   0,7884 |
| M2      |         0,07747 |              5/12 |                 3 |        2 |        117 |   0,8261 |

M2 còn bỏ sót 7/12 câu mơ hồ. [FSM](../app/nlu/) cần kiểm tra ngữ cảnh trước khi hành động. Không dùng 12 câu đã hiệu chỉnh để chứng minh độ an toàn.

**Ca thử thủ công cần rà lại.** Với “Tôi cần đặt lịch”, M1 và M2 cùng trả `ASK_PROCEDURE` dù người dùng muốn bắt đầu tìm lịch (`FIND_SLOT`). Cả hai đều vượt ngưỡng hỏi lại. Khi rà nhãn, phân biệt yêu cầu tìm lịch với “Tôi cần làm gì để đặt lịch?”. Ghi ca đã xem này vào nhóm hồi quy, tách khỏi bộ đánh giá độc lập.

### Đo trên CPU và khóa lựa chọn

`benchmark.json` ghi cấu hình máy và 3 lần đo trong một tiến trình riêng cho từng mô hình. Báo trung vị thời gian tạo đặc trưng, học, dự đoán, nạp joblib và p95. Mỗi lần làm nóng 20 lượt rồi lấy giá trị thứ 190 trong 200 lần dự đoán một câu đã sắp tăng. Kết quả này đo bộ phân loại trước hỏi lại. RAM đỉnh gồm cả tiến trình huấn luyện và nạp. Với M3, lần tạo đặc trưng đầu có thể bao gồm khởi tạo encoder.

Để chọn chính thức, bỏ `--demo`, dùng dữ liệu nhóm đã duyệt và chạy đủ M0–M3. Đo riêng [an toàn, p95 API và RAM toàn dịch vụ](../docs/NGHIEM_THU.md) cho từng ứng viên trên bộ phát triển. Để đo bản nhóm, dùng [quy trình FastAPI](../docs/HUY_AI.md#cách-tái-lập) với `AI_TEAM_CANDIDATE` thay cho `AI_DEMO_CANDIDATE`. Kết quả đặt tại `artifacts/team/api/`. Khi đã có số đo trên một lần huấn luyện mới, chạy `python -m training.lock_intent artifacts/team/measurements.json`. Tệp JSON gồm hai trường.

- `validation_sha256` trùng với SHA-256 của `artifacts/team/tuned/validation.json` đã dùng khi đo.
- `models` chứa các khóa `M1`, `M2`, `M3`. Mỗi mục cần `safety_passed` kiểu boolean và `api_p95_ms` tính bằng mili giây. Khi có số đo, ghi thêm `peak_ram_bytes` tính bằng byte để tham khảo.

Lệnh chọn theo tiêu chí bên dưới, dùng Macro-F1 **sau khi áp dụng ngưỡng**. `selection.lock.json` gắn lựa chọn với báo cáo, mô hình, ngưỡng và cách chia. Khi đã khóa, lưu trữ toàn bộ lần chạy trước khi tạo phiên bản tiếp theo. Việc khóa mô hình để chấm không tự kích hoạt bản phát hành trên FastAPI.

### Tiến độ đánh giá v1

- [x] Huy duyệt bản v1 gồm 960 câu ý định tổng hợp của ba phần. Ghi rõ nguồn AI trong báo cáo.
- [x] Khôi phục cách chia đã chốt và chạy lại M0–M3 ở chế độ nhóm. Dự đoán trên 144 câu hiệu chỉnh trùng với bản thử v1.
- [x] Khóa M3, đánh dấu H2 và chấm M0–M3 trên 144 câu kiểm tra tổng hợp.
- [ ] Thu 64 câu mới từ tám người ngoài nhóm để kiểm chứng H1.

## Huy · Nhận diện ý định (SVM 1)

M0 là bộ luật đối chứng. M1–M3 là ba cấu hình thử nghiệm của cùng bài toán 8 ý định. **M2 và SVM 2 là hai khái niệm khác nhau.** SVM 2 của Quân dự đoán khoa trên bộ dữ liệu riêng.

| Mã  | Phương pháp                                                     | Điểm cần kiểm chứng                                      |
| --- | --------------------------------------------------------------- | -------------------------------------------------------- |
| M0  | Dò từ khóa, ưu tiên cụm dài nhất rồi theo thứ tự luật cố định   | Nếu không khớp thì hỏi lại và tính sai khi chấm Accuracy |
| M1  | TF-IDF từ và cụm từ + Multinomial Naive Bayes (`MultinomialNB`) | Mốc học máy cơ bản, hiệu chỉnh n-gram và hệ số làm trơn  |
| M2  | TF-IDF từ và ký tự + LinearSVC                                  | Đánh giá lỗi gõ và câu thiếu dấu, hiệu chỉnh C           |
| M3  | MiniLM cố định + LinearSVC                                      | Đánh giá câu diễn đạt lại và chi phí mã hóa trên CPU     |

Huy phụ trách `split.py`, `train_intent.py` và `eval_intent.py`. Dùng cùng [cách chia theo họ câu](../data/). Chỉ học từ vựng và trọng số TF-IDF trên tập huấn luyện. M3 dùng [encoder của Hưng](../app/ml/) và chỉ huấn luyện bộ phân loại.

1. Hiệu chỉnh tham số và ngưỡng hỏi lại riêng cho từng cấu hình. Điểm quyết định của SVM không phải xác suất. Thử cả câu mơ hồ và ghi số lần trả lời sai, hỏi lại đúng hoặc hỏi lại thừa.
2. Trên bộ ca phát triển, loại cấu hình vi phạm điều kiện an toàn hoặc có p95 API vượt 2 giây. Trong M1–M3 còn lại, chọn Macro-F1 sau hỏi lại cao nhất trên tập hiệu chỉnh. Nếu hòa, ưu tiên p95 thấp hơn. Nếu cả hai chỉ số bằng nhau, giữ thứ tự M1, M2, M3. RAM chỉ dùng để báo cáo tài nguyên.
3. Khóa lựa chọn trước khi mở tập kiểm tra. Báo cáo M0–M3 trên cùng 144 câu bằng Accuracy, Macro-Precision, Macro-Recall, Macro-F1, F1 từng nhãn và ma trận nhầm lẫn. Báo riêng số câu thiếu dấu hoặc lỗi gõ và kết quả trên 64 câu ngoài nhóm.
4. Đo riêng thời gian nạp, tạo đặc trưng, huấn luyện và đánh giá trên cùng CPU. Chạy ba lần, báo trung vị. Với M3, tách lần đầu và lần dùng lại vector. Lưu cấu hình máy, phiên bản thư viện, mã chia tập, tham số, ngưỡng và phiên bản mô hình.

<a id="svm2"></a>

## Quân · Gợi ý chuyên khoa (SVM 2)

[Kế hoạch mở rộng SVM 2](../docs/SVM2_MO_RONG_README.md) mô tả các task dự kiến cho tên dịch vụ và điều hướng triệu chứng. Đây là phạm vi chưa triển khai. Quy trình và số đo v2 dưới đây vẫn là mốc hiện tại.


Chạy trong `services/ai` với Python 3.12 hoặc 3.13 trong môi trường ảo. Dùng [bộ chuyên khoa v2](../data/specialties/v2/). Bộ 160 câu cũ có mã khoa mô phỏng khác Catalog, chỉ giữ để kiểm tra dữ liệu lịch sử.

```powershell
uv pip install --torch-backend cpu -r requirements-dev.txt -r requirements-encoder.txt
python -m training.prepare_encoder
python -m training.prepare_specialty
python -m training.train_specialty
python -m training.eval_specialty
```

- `prepare_specialty` kiểm tra SHA-256 của CSV, mã khoa, bốn biến thể mỗi nhóm và [danh sách nhóm cố định](../data/specialties/v2/split.json). Thay dữ liệu phải tạo phiên bản mới. Không gộp các tệp nháp vào v2.
- `train_specialty` dùng phiên bản [MiniLM đã ghim](../app/ml/encoder-config.json), chỉ học trên 756 câu và chọn ngưỡng trên 108 câu. Đầu ra nằm trong `artifacts/releases/specialty/v2/` gồm `specialty-model.json` và `approved-phrases.json`. Thư mục `artifacts/` nằm ngoài Git.
- `eval_specialty` kiểm tra phiên bản và mã kiểm tra dữ liệu rồi đo trên 216 câu. Xem `specialty-metrics.json` cùng thư mục để tra từng khoa, tỷ lệ hỏi lại và ma trận nhầm lẫn. Hàng là nhãn thật, cột là dự đoán, `?` là hỏi lại. [Bảng kết quả và giới hạn](../docs/QUAN_AI.md#svm-2).

**Bật thử trên dịch vụ AI đã có cấu hình hợp lệ.** Mặc định để trống `AI_SPECIALTY_VERSION`. Nếu chạy Docker, đặt `AI_WITH_ENCODER=true` khi build. Đặt `AI_ENCODER_VERSION` bằng trường `revision` trong `app/ml/encoder-config.json` và `AI_SPECIALTY_VERSION=v2` khi chạy. Compose gắn `artifacts/releases` ở chế độ chỉ đọc. Cấu hình chung vẫn cần mô hình ý định, FAQ và cơ sở hợp lệ. Bản SVM 2 không tự kích hoạt SVM 1 hay xuất bản lên registry. Thiếu tệp hoặc sai phiên bản sẽ vô hiệu hóa gợi ý chuyên khoa, vẫn cho chọn khoa trực tiếp qua Catalog.

### So sánh S0–S3 ngoại tuyến

Sau khi chuẩn bị encoder và dữ liệu, chạy `python -m training.compare_specialty --run compact-01`. Mỗi lần dùng một mã mới. Thư mục `artifacts/specialty-experiments/<run>/` chứa tham số, kết quả, trọng số S3 và danh sách cụm đã duyệt. Lệnh này giữ nguyên bản đang chạy.

| Phương án | Cấu hình | Đúng | Sai | Hỏi lại | Macro-F1 |
| --- | --- | ---: | ---: | ---: | ---: |
| S0 | Từ điển | 76 | 0 | 140 | 0,4683 |
| S1 | TF-IDF từ + MultinomialNB, α = 2 | 184 | 32 | 0 | 0,8500 |
| S2 | TF-IDF từ và ký tự + LinearSVC, C = 1 | 208 | 8 | 0 | 0,9619 |
| S3 | MiniLM + LinearSVC, C = 1, điểm cao nhất > 0, chênh lệch ≥ 0,20 | 130 | 10 | 76 | 0,7209 |

- [Kiểm định chéo](../docs/results/specialty-v2/development.json) chia 756 câu thành 5 phần theo họ câu, học lại TF-IDF trong từng phần. S1 thử α ∈ {0,1 / 0,5 / 1 / 2} với từ đơn hoặc từ đơn và cặp từ. S2 thử C ∈ {0,25 / 1 / 4}. Chọn theo Macro-F1 trên dự đoán ngoài phần huấn luyện.
- S3 dùng chung vectơ MiniLM cố định, thử thêm C = 2 và 8. Với mỗi C, chọn một trong 18 cặp ngưỡng trên 108 câu hiệu chỉnh theo hiệu số đúng trừ sai, rồi ưu tiên ít sai và Macro-F1 cao. Chỉ xét C có số lỗi không vượt C = 1 ở cả kiểm định chéo và hiệu chỉnh. Xếp theo cùng quy tắc trên tập hiệu chỉnh, dùng Macro-F1 kiểm định chéo để phá hòa. [Cấu hình đã chọn](../docs/results/specialty-v2/selection.json) được ghi trước khi chấm tập kiểm tra.
- [Kết quả](../docs/results/specialty-v2/evaluation.json) trên 216 câu mô phỏng tính hỏi lại là bỏ sót nhãn thật. S1 và S2 luôn trả một khoa. S3 trước ngưỡng đúng 162, sai 54. Tra từ điển rồi dùng S3 đã hiệu chỉnh cho 151 đúng, 9 sai và 56 hỏi lại. Hội thoại còn tra Catalog, giới hạn 13 cụm và yêu cầu xác nhận. Bộ kiểm tra từng được xem trong các lần thử trước, cần bộ độc lập để đánh giá trên người dùng thật.
- Tùy chọn `--feedback <file.json>` dùng kết nối DB của AI để kiểm tra quyền. Tệp nội bộ là mảng gồm `review_id` (UUID), `text` (câu viết lại), `group_id` (họ mới bắt đầu bằng `FB-`), `department_code`, `deidentified: true` và `service_label_verified: true`. Người duyệt phải kiểm tra khử định danh, mã khoa và các biến thể cùng nghĩa. Lệnh kiểm tra trùng văn bản, mã họ, quyết định duyệt và hai quyền trước và sau huấn luyện. Chỉ bổ sung vào tập huấn luyện. Không đưa tệp này vào Git. Lần đo trên dùng 0 mẫu phản hồi.

## Triển khai SVM 2 v3

Phần này đã có code, nhưng gói mới vẫn là ứng viên. Xem [kết quả và giới hạn](../docs/results/specialty-v3/) trước khi bật thử. Giữ cấu hình môi trường đang chạy cho đến khi có quyết định phát hành.

### Huấn luyện ứng viên

Trong `services/ai`, dùng cùng môi trường Python và MiniLM đã chuẩn bị cho nhóm.

```powershell
python -m training.train_specialty_v3 --run quan-v3-thu-moi
```

Lệnh đọc bộ [v3 phát triển](../data/specialties/v3/), kiểm định chéo 5 phần theo họ, thử năm C, chọn ngưỡng trên validation rồi chấm test. Đầu ra mặc định là `artifacts/candidates/specialty/<run>/`. Mỗi lần chọn mã mới. Không ghi đè gói và không tự kích hoạt.

Ở v3, mỗi C chọn một trong 18 cặp ngưỡng trên validation bằng số đúng trừ hai lần số gợi ý khoa sai, sau đó ưu tiên ít gợi ý sai và Macro-F1 cao. Chỉ xét C không tăng gợi ý sai so với C = 1 trên cả validation và dự đoán ngoài phần train của kiểm định chéo. Chọn ứng viên bằng cùng tiêu chí validation, dùng Macro-F1 kiểm định chéo để phá hòa. Số đúng bao gồm nhãn cần hỏi thêm và ngoài phạm vi đúng, nên báo riêng phần dịch vụ. Các điểm kiểm định chéo sau hiệu chỉnh ngưỡng không phải số đo độc lập.


V3 giữ 1.080 câu dịch vụ, thêm 96 câu cần hỏi thêm hoặc ngoài phạm vi. Các phép khôi phục dấu và chuẩn hóa vector được học lại riêng trong từng nếp. Bộ nhãn gồm chín khoa, `ASK_MORE` và `OUT_OF_SCOPE`. Hai nhãn bổ sung là nhãn mô hình nội bộ, giữ nguyên hợp đồng ý định của API.

### Chạy qua runtime chung

Sau khi có gói hợp lệ, có thể chọn nó ở terminal bằng các tùy chọn sau. Cần có sẵn gói ý định team và FAQ preview.

```powershell
python -m training.preview_chat --team --specialty-version quan-v3-thu-moi --specialty-root artifacts/candidates --trace
```

Dùng `--trace` để biết lượt nào gọi mô hình và lượt nào dùng luật. Bản terminal vẫn dùng Catalog, giá và lịch mô phỏng. Web dùng cùng Dialogue qua FastAPI và các nguồn nghiệp vụ đã cấu hình.

API nạp gói từ `<AI_RELEASE_DIR>/specialty/<AI_SPECIALTY_VERSION>/`. Việc chép ứng viên sang khu vực phát hành và chọn biến môi trường là bước triển khai riêng sau review. Gói gồm `specialty-model.json` và `manifest.json`. Khi kiểm tra checksum, schema hoặc encoder thất bại, tắt gợi ý chuyên khoa và giữ khả năng chọn danh mục thủ công.

### Phạm vi triệu chứng

`AI_SPECIALTY_SYMPTOMS_ENABLED` mặc định `false`, có trong Settings và Compose. Khi bật, cần gói v3 và `navigation-policy.json` có checksum trong manifest. Chưa có chính sách triệu chứng được duyệt đi kèm repo. Vì vậy hiện chỉ kiểm thử luồng bằng fixture giả lập.

Dùng [mẫu chính sách chờ duyệt](../data/specialties/navigation-policy.template.json) để chuẩn bị nội dung. Điền cơ sở, nguồn, người duyệt có thật, thời gian hiệu lực và route sau khi rà soát. Định nghĩa chính xác trong `app/nlu/specialty_policy.py`.

Mỗi route có `id`, các `phrases` đã rà soát và `source_ref`. Route trực tiếp có `code`. Route hỏi thêm có `question` và `choices` ánh xạ câu trả lời sang mã khoa. Cụm ban đầu và câu trả lời phải khớp nội dung đã duyệt. Chính sách hiện thực hiện phạm vi có kiểm soát này, chưa hiểu tự do mọi triệu chứng.

Sau khi có gói được duyệt và dữ liệu được phép sử dụng, tạo ứng viên mới cùng chính sách.

```powershell
python -m training.train_specialty_v3 --run quan-v3-reviewed --policy artifacts/navigation-reviewed.json --facility MA_CO_SO
```

Chỉ các cụm và lựa chọn đã duyệt trong policy được thêm vào train, dưới các họ mới. Kiểm tra trùng văn bản với toàn bộ tập đã khóa. Việc chống trùng ý nghĩa cần người rà soát. Tùy chọn này không nhận trực tiếp phản hồi bệnh nhân. Muốn sử dụng phản hồi phải hoàn tất khử định danh và quyền trước khi biên soạn nội dung được duyệt.

Runtime đọc lại checksum và hiệu lực policy mỗi lượt, kể cả lúc xác nhận khoa. Sai cơ sở, hết hạn, tệp thay đổi hoặc mất nguồn đều ngừng điều hướng triệu chứng. Không có route phù hợp thì hướng dẫn liên hệ nhân viên. Nếu model và route không cùng mã khoa thì không gợi ý. Tối đa hai lượt hỏi chưa giải quyết, sau đó đưa hướng dẫn liên hệ. Thông báo này chưa tạo livechat hoặc phiếu chuyển nhân viên.

### Kiểm thử và rollback

```powershell
python -m pytest tests/test_specialty_navigation.py tests/test_specialty_api.py -q
```

Các test API dùng `AI_TEST_DATABASE_URL` trỏ tới PostgreSQL kiểm thử riêng. Không trỏ bộ test vào database demo đang dùng. Test luồng triệu chứng dùng fixture ghi rõ mô phỏng, không có giá trị xác minh nhãn y khoa.

Context mới nằm trong JSONB hiện có, không thêm migration SQL. Đã kiểm tra tương thích với context cũ. Trước khi rollback về code chưa biết trường `navigation`, dừng ghi mới và chạy kiểm kê các phiên đang có ngữ cảnh mới.

```powershell
python -m training.reset_specialty_context
```

Sau khi kiểm tra đúng database và phạm vi, `--apply` cho hết hạn đúng các phiên còn hoạt động có navigation, giữ nguyên lịch sử tin nhắn. Lệnh ghi database chỉ dùng khi thực sự triển khai rollback và được người vận hành cho phép. Những phiên thường khác được giữ nguyên.

Gói v2 tiếp tục nạp theo đường cũ. Thứ tự migration, endpoint, enum Intent và cấu trúc Reply công khai không đổi.

## Hưng · Truy xuất FAQ

`index_faq.py` và `eval_faq.py` so sánh **BM25** với **MiniLM + cosine** trên cùng 48 FAQ và 96 truy vấn độc lập. Báo Recall@3, MRR và thời gian truy xuất. Phân tích trường hợp hai cách xếp hạng khác nhau, câu thiếu căn cứ và FAQ hết hạn. `review_feedback.py` chỉ xuất mẫu đủ quyền và đã duyệt.

## Phiên bản tích hợp

V1 dùng cấu hình đã chọn. Với V2, xác định bước sai trước khi sửa nhãn, luật, FAQ hoặc mô hình. Chạy lại ca lỗi để kiểm tra hồi quy. Chỉ kết luận có cải thiện khi so V1 và V2 trên cùng bộ độc lập chưa dùng để sửa. Giữ V1 nếu chưa đủ bằng chứng hoặc V2 phát sinh lỗi an toàn. Xem [kế hoạch nghiệm thu](../docs/NGHIEM_THU.md).


## Gói tương thích r4 — 01/01/2027

Xem [dữ liệu, xuất–nhập gói và rollback](../docs/MODEL_PACKAGING.md). r4 khóa tiền xử lý cùng mô hình và bổ sung ZIP chung M3/SVM 2/FAQ. Policy nghiên cứu là DRAFT, chưa kiểm định lâm sàng. AI_INTENT_VERSION chọn release đã đăng ký mà không đổi active chung. Số đo r3 giữ nguyên, r4 không train lại.
