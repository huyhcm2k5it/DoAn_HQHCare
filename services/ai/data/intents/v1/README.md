# Bộ ý định v1 của nhóm HQH Care

**Đã chốt cho SVM 1.** Huy duyệt 960 câu tổng hợp do AI soạn để nhóm huấn luyện và so sánh M0–M3. [Xác nhận](approval.json) gắn với đúng CSV và cách chia v1. Giữ nguyên `ai_draft_*` để truy được nguồn. Chưa có xác nhận rà soát chéo riêng của các thành viên khác. Quyết định này chỉ áp dụng cho dữ liệu ý định. Việc khóa mô hình, duyệt FAQ và thu 64 câu độc lập được thực hiện riêng.

## Tệp chuẩn

- [intents.csv](intents.csv) giữ 960 mã câu, nhãn và nguồn của ba tệp [Huy](../../drafts/huy.csv), [Quân](../../drafts/quan/quan.csv), [Hưng](../../drafts/hung/intent_examples.csv). Mỗi nguồn có 40 câu cho mỗi nhãn.
- [split.json](split.json) là bản chia cố định theo ID, kèm SHA-256 của CSV và từng tập sau chuẩn hóa. Không chạy lại phép chia thông thường cho v1.
- [Mã khôi phục](../../../training/intent_v1.py) kiểm tra tệp trước khi xuất. Không ghi đè thư mục đã có dữ liệu khác. Không sửa v1 tại chỗ khi bổ sung câu mới.

| Tập | Huy | Quân | Hưng | Số câu mỗi nhãn | Tổng |
| --- | ---: | ---: | ---: | ---: | ---: |
| Học | 242 | 224 | 206 | 84 | 672 |
| Hiệu chỉnh | 64 | 48 | 32 | 18 | 144 |
| Kiểm tra | 14 | 48 | 82 | 18 | 144 |
| Tổng | 320 | 320 | 320 | 120 | 960 |

## Kiểm tra chất lượng

- 960 ID duy nhất, 8 nhãn × 120 câu. Mỗi phần có đúng 40 câu cho mỗi nhãn. Không phát hiện câu trùng nguyên văn sau chuẩn hóa chữ, khoảng trắng và dấu câu.
- 265 họ câu được giữ nguyên trong từng tập, lần lượt 176 / 42 / 47 họ. Khi bỏ thêm dấu tiếng Việt, còn 880 chuỗi khác nhau. Các biến thể trùng nhau theo phép kiểm tra này đều cùng họ, cùng nhãn và cùng tập.
- Khi rà trùng bằng độ tương đồng cosine của TF-IDF ký tự 3–5 trong từ sau bỏ dấu, có 3 cặp khác tập đạt từ 0,80 trở lên. Cả ba đều nằm giữa tập học và hiệu chỉnh. Hai cặp hỏi tòa nhà của khoa Tim mạch và nhà thuốc. Cặp còn lại hỏi lối đi và dịch vụ của cùng khoa. Giữ các câu này vì khác đối tượng hoặc khác yêu cầu. Phép rà trùng tách riêng khỏi mô hình huấn luyện.
- 144 câu kiểm tra cân bằng theo nhãn nhưng tỷ lệ nguồn chênh nhau. Kết quả phản ánh bộ tổng hợp, cần đo riêng trên người ngoài nhóm.

## Quyết định khi chốt

1. Giữ nhãn, mã và nguồn gốc. Chuẩn hóa Unicode, chữ thường và khoảng trắng. Biên tập 16 câu gồm chín câu hỏi lặp “không được không”, một câu lặp lời nhờ, bốn cách hỏi về đổi giờ đã đặt, một câu chọn thẻ và một câu hỏi đường tới khu lấy mẫu. Các bản nháp giữ nguyên để tra lại theo ID.
2. Đối chiếu [các họ gần nghĩa](../../drafts/hung/README.md) và [phiếu rà soát](../../drafts/hung/REVIEW_QUAN.md). Gộp các biến thể cùng yêu cầu, kể cả khi khác người soạn, từ 360 mã họ ban đầu còn 265 họ. `group_id` có thể mang tiền tố của người khác. Dùng `source` để đếm đóng góp. Mỗi họ chỉ thuộc một tập.
3. Chia theo nhãn, seed 42. Giữ ngoài tập kiểm tra các họ có ID từng dùng học hoặc hiệu chỉnh ở demo cũ, cùng một số họ đã phân tích lỗi. Chọn đủ 18 câu kiểm tra mỗi nhãn theo nguyên họ, rồi 18 câu hiệu chỉnh, số còn lại dùng học. Danh sách ID trong manifest quyết định thành viên mỗi tập.
4. Tập kiểm tra v1 không trùng ID với tập học và hiệu chỉnh của demo cũ. Có 14 ID thuộc tập kiểm tra demo cũ. Tỷ lệ nguồn khác nhau giữa các tập do giữ nguyên họ. Câu gốc đã có trong kho mã và một số tình huống đã được thảo luận khi sửa lỗi, nên muốn đánh giá khả năng tổng quát hóa cần thêm [bộ câu độc lập và kiểm tra chéo](../../../docs/NGHIEM_THU.md).

## Dùng chung

Từ `services/ai`, dùng Python của môi trường ảo. Lệnh đầu khôi phục `intents.csv`, `split.json`, `train.csv`, `validation.csv` và `test.csv` vào `artifacts/team/`. Bản chia `team` giữ nguyên toàn bộ ID và mã kiểm tra từng tập, bổ sung xác nhận duyệt. Khi đã có [MiniLM PyTorch](../../../docs/HUNG_ENCODER.md), chạy tiếp hai lệnh sau.

```powershell
python -m training.intent_v1 --team
$revision = (Get-Content -Raw app/ml/encoder-config.json | ConvertFrom-Json).revision
python -m training.train_intent --tune --encoder-version $revision --cache-embeddings
python -m training.benchmark --tuned --encoder-version $revision
```

Lệnh `python -m training.intent_v1` không có `--team` giữ bản thử tách biệt ở `artifacts/intent-v1/`. Máy chưa có MiniLM có thể huấn luyện M0–M2 trong thư mục thử riêng. Không chạy `training.split` để chia lại v1. Lệnh `training.prepare --demo` dùng bộ cũ. Bản nháp rời và dữ liệu AI bổ sung vẫn bị từ chối trong chế độ `team`.

## Số đo tham khảo trên 144 câu hiệu chỉnh

| Phương pháp | Đúng trước hỏi lại | Macro-F1 trước hỏi lại | Macro-F1 sau ngưỡng hỏi lại |
| --- | ---: | ---: | ---: |
| M0 · Luật | 76 | 0,5982 | — |
| M1 · TF-IDF từ + MultinomialNB | 117 | 0,8166 | 0,8189 |
| M2 · TF-IDF từ và ký tự + LinearSVC | 119 | 0,8276 | 0,8240 |
| M3 · MiniLM + LinearSVC với ngữ cảnh tiếng Việt | 124 | 0,8629 | 0,8734 |

Đo trên CPU với Python 3.13.2, scikit-learn 1.8.0 và MiniLM revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. M2 đúng và M3 sai ở 10 câu. Chiều ngược lại có 15 câu. Riêng `UPDATE_REQUEST`, M3 đúng 13/18, nhầm 2 câu sang `FIND_SLOT`, 1 sang `ASK_LOCATION` và 2 sang `STOP_OR_RESET`. Xem [đối chiếu các phiên bản M3](../../../training/#m3-trên-bộ-ý-định-v1).

Bảng trên dùng tập hiệu chỉnh để chọn tham số. Sau khi khóa M3, nhóm đã chấm [144 câu kiểm tra riêng](../../../docs/results/intent-v1/). Macro-F1 của M3 đạt 86,75% trước hỏi lại và 84,33% sau hỏi lại. Chỉ số sau hỏi lại chưa đạt mục tiêu 85%. Không dùng tập kiểm tra này để điều chỉnh ngưỡng.
