# Bộ ý định v1 của nhóm HQH Care

**Phạm vi** — Đây là bản cố định để ba thành viên so sánh M0–M3 trên câu tiếng Việt do AI soạn. Không dùng 640 câu bổ sung của bản demo cũ. Dữ liệu giữ nguyên nguồn `ai_draft_*` và chế độ `demo`. Bản này chưa phải mẫu người dùng độc lập và không đủ điều kiện phát hành qua registry.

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

## Quyết định khi chốt

1. Giữ nhãn, mã và nguồn gốc. Chuẩn hóa Unicode, chữ thường và khoảng trắng. Biên tập 16 câu gồm chín câu hỏi lặp “không được không”, một câu lặp lời nhờ, bốn cách hỏi về đổi giờ đã đặt, một câu chọn thẻ và một câu hỏi đường tới khu lấy mẫu. Các bản nháp giữ nguyên để tra lại theo ID.
2. Đối chiếu [các họ gần nghĩa](../../drafts/hung/README.md) và [phiếu rà soát](../../drafts/hung/REVIEW_QUAN.md). Gộp các biến thể cùng yêu cầu, kể cả khi khác người soạn, từ 360 mã họ ban đầu còn 265 họ. `group_id` có thể mang tiền tố của người khác. Dùng `source` để đếm đóng góp. Mỗi họ chỉ thuộc một tập.
3. Chia theo nhãn, seed 42. Giữ ngoài tập kiểm tra các họ có ID từng dùng học hoặc hiệu chỉnh ở demo cũ, cùng một số họ đã phân tích lỗi. Chọn đủ 18 câu kiểm tra mỗi nhãn theo nguyên họ, rồi 18 câu hiệu chỉnh, số còn lại dùng học. Danh sách ID trong manifest quyết định thành viên mỗi tập.
4. Tập kiểm tra v1 không trùng ID với tập học và hiệu chỉnh của demo cũ. Có 14 ID thuộc tập kiểm tra demo cũ. Tỷ lệ nguồn khác nhau giữa các tập do giữ nguyên họ. Câu gốc đã có trong kho mã và một số tình huống đã được thảo luận khi sửa lỗi, nên muốn đánh giá khả năng tổng quát hóa cần thêm [bộ câu độc lập và kiểm tra chéo](../../../docs/NGHIEM_THU.md).

## Dùng chung

Từ `services/ai`, dùng Python của môi trường ảo. Lệnh đầu khôi phục các tệp vào `artifacts/intent-v1/`. Lệnh sau huấn luyện và hiệu chỉnh cả bốn phương pháp khi đã có [MiniLM PyTorch](../../../docs/HUNG_ENCODER.md).

```powershell
python -m training.intent_v1
python -c "import json; from training.intent_v1 import OUTPUT; from training.train_intent import train; from app.ml.encoder import CONFIG_PATH; train(OUTPUT, demo=True, tune=True, encoder_version=json.loads(CONFIG_PATH.read_bytes())['revision'])"
```

Máy chưa có MiniLM có thể chạy M0–M2 bằng `train(OUTPUT, demo=True, tune=True)` trong thư mục riêng. Không thay kết quả đã đo của M3 bằng kết quả thiếu mô hình. Lệnh `training.prepare --demo` dùng bộ cũ. Chế độ `team` vẫn từ chối nguồn AI chưa duyệt.

## Số đo tham khảo trên 144 câu hiệu chỉnh

| Phương pháp | Đúng trước hỏi lại | Macro-F1 trước hỏi lại | Macro-F1 sau ngưỡng hỏi lại |
| --- | ---: | ---: | ---: |
| M0 · Luật | 76 | 0,5982 | — |
| M1 · TF-IDF từ + MultinomialNB | 117 | 0,8166 | 0,8189 |
| M2 · TF-IDF từ và ký tự + LinearSVC | 119 | 0,8276 | 0,8240 |
| M3 · MiniLM + LinearSVC với ngữ cảnh tiếng Việt | 123 | 0,8563 | 0,8529 |

Đo trên CPU với Python 3.13.2, scikit-learn 1.8.0 và MiniLM revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. M2 đúng và M3 sai ở 11 câu. Chiều ngược lại có 15 câu. Riêng `UPDATE_REQUEST`, M3 đúng 12/18, nhầm 3 câu sang `FIND_SLOT`, 1 sang `ASK_LOCATION` và 2 sang `STOP_OR_RESET`. Xem [đối chiếu các phiên bản M3](../../../training/#m3-trên-bộ-ý-định-v1).

Các con số này được tính trên tập đã dùng để chọn tham số. Chưa chấm 144 câu kiểm tra, chưa khóa mô hình và chưa xác nhận đạt mục tiêu Macro-F1 0,85.
