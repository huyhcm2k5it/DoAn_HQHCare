# Bàn giao phần AI của Huy

**Trạng thái** — Huy đã [duyệt bộ ý định v1](../data/intents/v1/approval.json) và [khóa M3 trước khi chấm 144 câu kiểm tra](results/intent-v1/). Macro-F1 sau hỏi lại đạt 84,33%, còn thiếu 0,67 điểm phần trăm so với mục tiêu. FastAPI được đo riêng bằng dữ liệu mô phỏng trên máy. Chưa phát hành lên Neon. RAM đỉnh được ghi nhận để ước tính tài nguyên triển khai. Chưa có cơ sở thay phiên bản triển khai.

## Các phần đã ghép

| Đầu việc | Nơi đối chiếu | Điều nhóm cần giữ khi ghép |
| --- | --- | --- |
| Hợp đồng và FastAPI | [OpenAPI](../../../contracts/http/ai.openapi.json), [khởi động](../app/bootstrap.py), [kiểm thử](../tests/test_runtime.py) | Cùng mã phiên, phiên bản ngữ cảnh, mã gợi ý và quyền người dùng |
| SVM 1 | [Huấn luyện](../training/), [hàm dự đoán](../app/nlu/intent.py) | Tám nhãn. Khi cần hỏi lại, trả `intent=None`. Chỉ nạp một encoder đúng revision cho mỗi tiến trình |
| Trích điều kiện và giữ trạng thái | [Slots](../app/nlu/slots.py), [DST](../app/dialogue/dst.py) | Khi hỏi chen hoặc lời sửa chưa rõ, giữ điều kiện và thẻ hợp lệ. Không tự xóa theo dự đoán |
| Catalog và lọc trước khi xếp hạng | [CA-001–003](../app/clients/catalog.py), [điều kiện bắt buộc](../app/reco/filters.py) | Giá thiếu không được coi là 0 đồng. Để Quân kiểm tra lại chỗ và giá trước khi chuyển trang |
| Lưu và khôi phục phiên bản | [Migration](../alembic/versions/003_models.py), [quy trình](../app/ml/), [kiểm thử V1 → V2 → V1](../tests/test_registry.py) | Gắn đúng dữ liệu, luật, FAQ và mô hình. Chỉ ghi điểm kiểm tra cho lần đã khóa |
| Đóng gói | [Dockerfile](../Dockerfile), [Compose AI](../../../infra/compose/compose.ai.yaml) | Dựng ảnh có encoder nếu cần M3. Không đặt mật khẩu trong ảnh, không chạy migration khi khởi động |

Phần dữ liệu dự thảo của Huy gồm 320 câu ý định, 52 câu chuyên khoa, 16 FAQ, 32 truy vấn và 34 kịch bản hội thoại. Xem [phân bổ dữ liệu](../data/drafts/) và [trách nhiệm khi ghép](THONG_NHAT_TICH_HOP.md). Phê duyệt v1 chỉ áp dụng cho câu ý định đã gộp. Các loại dữ liệu còn lại và quyền dùng phản hồi được duyệt riêng.

## Kết quả hiệu chỉnh trên bộ v1

Bộ [v1](../data/intents/v1/) gồm 960 câu do AI soạn. Giữ nguyên cách chia theo họ câu, học trên 672 câu và hiệu chỉnh trên 144 câu. 144 câu kiểm tra được giữ riêng đến khi khóa cấu hình. Đã thử nhiều cách ghi chủ đề trên cùng tập hiệu chỉnh nên điểm có thể lạc quan.

| Bản | Đúng trước hỏi lại | Macro-F1 trực tiếp | Macro-F1 sau hỏi lại | Câu mơ hồ được hỏi lại |
| --- | ---: | ---: | ---: | ---: |
| M0 theo luật | 76/144 | 0,5982 | — | — |
| M1 | 117/144 | 0,8166 | 0,8189 | 2/12 |
| M2 | 119/144 | 0,8276 | 0,8240 | 2/12 |
| M3 ghép chủ đề cuối câu | 123/144 | 0,8563 | 0,8529 | 10/12 |
| M3 đặt chủ đề đầu câu | 124/144 | 0,8629 | 0,8734 | 11/12 |

M3 dùng MiniLM cố định và LinearSVC với C = 4. Thay đổi chỉ áp dụng ở đầu vào phân loại ý định, phần trích ngày, giờ và phí vẫn đọc câu ban đầu. Sau khi đặt ngưỡng 0,06312, M3 mới trả đúng 120 câu, sai 10 và hỏi lại 14. Trong 14 câu đó, 10 dự đoán ban đầu sai, 4 đúng. Accuracy còn 83,33%. Macro-F1 tăng vì giảm số dự đoán sai cho các nhãn. Hai chỉ số phản ánh hai khía cạnh khác nhau. Các nhãn khó nhất là sửa điều kiện và chọn thẻ, mỗi nhãn đúng trực tiếp 13/18.

**Kiểm tra chéo.** Với C = 4 cho cả hai bản, chia 672 câu học thành 4 phần theo họ bằng `StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=42)`. Mỗi vòng học lại từ điển khôi phục dấu, trung bình và LinearSVC trên ba phần rồi dự đoán phần còn lại. Gộp dự đoán trực tiếp của cả bốn vòng, bản cũ đúng 601/672 với Macro-F1 0,8940. Bản mới đúng 608/672 với Macro-F1 0,9043. Bản mới cao hơn ở hai vòng và thấp hơn ở hai vòng. Trên 144 câu hiệu chỉnh, dự đoán từng câu qua `predict_intent` trùng với kết quả theo lô cả về nhãn và quyết định hỏi lại.

Lần huấn luyện có tạo bộ nhớ đệm mất 28,9 giây. Chạy lại ngay trên cùng tiến trình mất 3,3 giây. Mã kiểm tra ba tệp mô hình và dự đoán hiệu chỉnh đều giống nhau. Đây là số đo một cặp lần chạy trên CPU. Khi câu, thứ tự, bộ mã hóa hoặc cách chuẩn hóa thay đổi, phải tính lại các vector bị ảnh hưởng.

## Kiểm tra toàn luồng trên máy

Khi khóa M3 ở chế độ nhóm, p95 của M1, M2 và M3 lần lượt là 46,1 ms, 36,7 ms và 204,6 ms. Xem [điều kiện đo và kết quả từng ứng viên](results/intent-v1/).

### Lần đo thử trước đó

[Đo API](../training/benchmark_chat.py) trong từng tiến trình pytest riêng bằng FastAPI TestClient, PostgreSQL cục bộ, chỉ mục BM25 hai câu và HTTP mô phỏng Identity, Catalog, Appointment. M3 dùng trọng số PyTorch thật. Mỗi phiên tìm lịch, hỏi quầy, hỏi phí, đưa yêu cầu mơ hồ rồi chọn thẻ. Bỏ 4 phiên đầu và giữ 40 phiên tiếp theo, kể cả lỗi. Không tính thời gian tạo phiên. Lấy số thứ 190 sau khi sắp tăng 200 thời gian. Hai cột SQL và HTTP là p95 của tổng thời gian thành phần theo lượt, không cộng để suy ra p95 API.

| Bản | Đúng hành động | p95 API (ms) | p95 SQL (ms) | p95 HTTP mô phỏng (ms) | RAM đỉnh (MB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| M1 | 200/200 | 56,8 | 19,3 | 3,0 | 201,5 |
| M2 | 200/200 | 52,6 | 16,6 | 2,9 | 204,0 |
| M3 cùng đợt trên | 200/200 | 422,4 | 13,7 | 3,3 | 1285,2 |
| M3 đo lại riêng | 200/200 | 72,1 | 9,1 | 2,1 | 1285,8 |

Cả ba dưới ngưỡng 2 giây trong lần đo này. Số đo RAM gồm cả trình kiểm thử. Lần chạy chưa dùng mạng Neon hoặc chỉ mục FAQ đã duyệt. Trong đợt đầu có tác vụ Docker trên máy. Khi dừng Docker và các bộ kiểm thử khác, p95 của M3 giảm và RAM đỉnh gần như giữ nguyên. Chưa thể quy chênh lệch độ trễ cho riêng mô hình. Cần đo lại trong tiến trình phục vụ trên môi trường triển khai trước khi phát hành.

[100 ca hồi quy](../training/conversation_cases.py) chạy riêng qua FSM trên nguồn lịch cố định. Cả hai bản M3 hoàn thành 100/100 ca, đúng 10/10 ca ngoài phạm vi và không xuất thẻ sai điều kiện. M0 cũng đạt 100/100. Nhiều ca đi qua luật của FSM. Chưa chứng minh M3 giúp hoàn thành thêm hội thoại. Tệp đối chiếu luôn có `independent=false`.

## Phạm vi kiểm thử

- AI có 606 bài kiểm thử đạt với PostgreSQL 18 cục bộ và MiniLM PyTorch. Bộ chạy chung bỏ qua ba bài. Đã đo FastAPI riêng cho M1, M2 và M3. Hai bài còn lại cần Gateway có phiên và lịch mẫu, hoặc SVM 2 với lịch khoa Mắt trên Catalog và Appointment cục bộ. Bốn ca ONNX được loại khỏi lượt chạy vì máy chỉ có trọng số PyTorch.
- Web qua 440 bài kiểm thử trong 41 tệp và build thành công. Kiểm thử giao diện dùng môi trường jsdom.
- Compose riêng của AI hợp lệ. Compose toàn hệ thống mới kiểm tra cấu trúc với `--no-interpolate`, còn thiếu biến môi trường các dịch vụ dùng chung. Chưa kiểm chứng ảnh Docker mới hoặc toàn bộ vòng đời trên Neon test.

## Cách tái lập

Để huấn luyện bản nhóm, dùng [quy trình đã duyệt](../data/intents/v1/#dùng-chung). Phần dưới tái lập kết quả mô phỏng riêng của FastAPI.

Từ `services/ai`, dùng môi trường Python 3.13 đã cài thư viện kiểm thử và [MiniLM CPU](HUNG_ENCODER.md). Giữ bản sao kết quả trước nếu cần so sánh. Các lệnh ghi vào `artifacts/intent-v1/`. Chỉ dùng mô hình do chính nhóm huấn luyện.

```powershell
python -m training.intent_v1
python -m training.train_intent --intent-v1 --tune --cache-embeddings
python -m training.benchmark --intent-v1 --tuned
python -m training.eval_conversations --model-dir artifacts/intent-v1 --candidate M3
```

Để đo API, đặt `AI_TEST_DATABASE_URL` trỏ đến PostgreSQL cục bộ dành riêng cho thử nghiệm, địa chỉ 127.0.0.1, database `hqh_ai_test`. Mỗi lần đo tạo và xóa schema tạm. Tuyệt đối tránh đưa URL của `ai_db` vào biến thử nghiệm. Chạy mỗi ứng viên trong một tiến trình riêng.

```powershell
try {
    foreach ($candidate in 'M1','M2','M3') {
        $env:AI_DEMO_CANDIDATE = $candidate
        python -m pytest -q -s tests/test_runtime.py::test_benchmark_chat
        if ($LASTEXITCODE -ne 0) { throw "Kiểm tra $candidate thất bại" }
    }
} finally {
    Remove-Item Env:AI_DEMO_CANDIDATE -ErrorAction SilentlyContinue
}
python -m training.compare_releases artifacts/intent-v1/api/M2.json artifacts/intent-v1/api/M3.json --out artifacts/intent-v1/api/doi-chieu.md
```

Mở `tuned/comparison.html` để xem ma trận nhầm lẫn. Mỗi tệp `api/M*-details.json` ghi số lượt lỗi, thời gian và mã báo cáo hiệu chỉnh. Khi đổi bản M3, lưu thư mục cũ và so hai tệp `api/M3.json` của hai lần chạy.

## Điều kiện trước khi nghiệm thu

1. Nhóm chốt mã khoa, quyền dùng FAQ và các trường hợp bất đồng nhãn còn lại. Hưng chuẩn bị chỉ mục, ngưỡng và bản encoder tương ứng. Quân giữ bộ 100 ca độc lập.
2. Huy đo lại p95 và RAM trên môi trường tích hợp, gồm cả lỗi, ghi riêng độ trễ Neon và dịch vụ nghiệp vụ. Kiểm tra Envoy, xác thực thật, widget và khả năng đặt lịch thủ công khi AI dừng. Kiểm tra lại [an toàn và độ trễ](../training/README.md#huy--nhận-diện-ý-định-svm-1) trước khi phát hành.
3. Giữ nguyên M3 và ngưỡng đã khóa. [H2](results/intent-v1/) đã có kết quả trên bộ v1. Còn cần thu 64 câu mới từ 8 người ngoài nhóm để [đánh giá H1](../training/#đánh-giá-sau-khi-khóa-lựa-chọn). Ghi chỉ số qua `record-test` sau khi đăng ký phiên bản.
4. Đối chiếu hai phiên bản trên cùng [100 ca độc lập](NGHIEM_THU.md#so-sanh-v1-v2). Giữ V1 nếu V2 không cải thiện số ca hoàn thành hoặc còn lỗi an toàn. Tách kết quả H3 thử với người dùng khỏi điểm phân loại.
