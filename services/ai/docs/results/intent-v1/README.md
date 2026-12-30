# SVM 1 · Kết quả kiểm tra ý định v1

**M3 đạt Macro-F1 84,33% sau hỏi lại**, thấp hơn [mục tiêu 85%](../../NGHIEM_THU.md) 0,67 điểm phần trăm. Trước khi áp dụng ngưỡng, M3 dự đoán đúng 125/144 câu, đạt Accuracy 86,81% và Macro-F1 86,75%.

## Vì sao chọn M3?

[Bộ v1](../../../data/intents/v1/) có 960 câu tổng hợp do AI soạn, Huy đã duyệt. Nhóm chia theo họ câu, dùng 672 câu để học và 144 câu để hiệu chỉnh. Cả ba ứng viên qua kiểm tra an toàn trên các ca phát triển và có p95 API dưới 2 giây. M3 có Macro-F1 sau hỏi lại cao nhất trên tập hiệu chỉnh. RAM chỉ dùng để ước tính tài nguyên.

| Ứng viên | Macro-F1 hiệu chỉnh sau hỏi lại | p95 API cục bộ |
| --- | ---: | ---: |
| M1 · TF-IDF + Naive Bayes | 81,89% | 46,1 ms |
| M2 · TF-IDF từ và ký tự + LinearSVC | 82,40% | 36,7 ms |
| M3 · MiniLM + LinearSVC | 87,34% | 204,6 ms |

Mỗi ứng viên chạy 20 lượt làm nóng và 200 lượt đo qua FastAPI TestClient, PostgreSQL 18 cục bộ, BM25 với hai mục FAQ và HTTP mô phỏng. Cả ba hoàn thành 100/100 ca hồi quy riêng, không trả thẻ sai điều kiện. Cần đo thêm với dịch vụ thật và 100 hội thoại độc lập.

Commit `56c1539` lưu [số đo phát triển](development.json), [lựa chọn M3](selection.lock.json) và [cờ H2](h2.csv) trước khi chấm tập kiểm tra. M3 dùng MiniLM PyTorch cố định, LinearSVC với C = 4 và ngưỡng hỏi lại 0,06311772950587757.

## Kết quả trên 144 câu kiểm tra

Mỗi nhãn có 18 câu. Cột “Hỏi lại” gồm cả trường hợp M0 không khớp luật. Câu bị hỏi lại vẫn nằm trong mẫu số khi tính Accuracy và làm giảm recall của nhãn thật.

| Bản | Đúng trực tiếp | Macro-F1 trực tiếp | Đúng sau ngưỡng | Sai sau ngưỡng | Hỏi lại | Macro-F1 sau ngưỡng |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| M0 · Luật | 76 | 59,63% | 76 | 35 | 33 | 59,63% |
| M1 | 110 | 76,35% | 109 | 33 | 2 | 75,97% |
| M2 | 115 | 79,77% | 114 | 27 | 3 | 79,99% |
| M3 | 125 | 86,75% | 113 | 8 | 23 | 84,33% |

M3 tránh được 11 dự đoán sai nhưng hỏi lại cả 12 câu vốn đúng. Accuracy trên toàn bộ 144 câu còn 78,47%. Trong 121 câu M3 trả lời ngay, 113 câu đúng (93,39%). Hai nhãn `UPDATE_REQUEST` và `STOP_OR_RESET` chiếm 14/23 lần hỏi lại. Với mỗi nhãn, M3 đúng 9 câu, sai 2 và hỏi lại 7.

**H2** · Trong 23 câu đánh dấu không dấu, M1 đúng 16 và M2 đúng 17. M2 đúng thêm câu `HNG-STOP_OR_RESET-14-4`. Không có câu nào được đánh dấu lỗi gõ. Chênh lệch một câu chưa đủ để kết luận về các kiểu lỗi khác.

**Giới hạn** · Kết quả phản ánh dữ liệu tổng hợp. Cần đánh giá H1 trên 64 câu từ 8 người ngoài nhóm. Giữ nguyên ngưỡng đã khóa và dùng bộ độc lập mới nếu điều chỉnh mô hình.

## Đối chiếu kết quả

[Báo cáo đầy đủ](evaluation.json) có ma trận nhầm lẫn, điểm từng nhãn và mã kiểm tra của bản khóa, tập kiểm tra và cờ H2. Từ `services/ai`, chạy lệnh dưới đây để tính lại chỉ số từ ma trận và kiểm tra sự khớp nhau giữa các tệp. Bước này không tải MiniLM và không kết nối Neon.

```powershell
python -m pytest -q tests/test_intent_v1_results.py
```

Để chấm lại từ mô hình đã lưu, xem [quy trình đánh giá sau khi khóa](../../../training/#đánh-giá-sau-khi-khóa-lựa-chọn).
