# Tra cứu câu hỏi thường gặp

<a id="faq-release"></a>

## Thử trên máy và tạo gói theo phiên bản

Các lệnh bên dưới dùng Git Bash trên Windows. Chạy lệnh đầu từ bất kỳ thư mục nào trong repo, sau đó giữ nguyên thư mục `services/ai`. Xem [kết quả và các hạn chế](../../docs/HUNG_FAQ_VALIDATION.md). Thư mục `artifacts/` nằm ngoài Git.

### Trò chuyện nhiều lượt và tìm lịch mô phỏng

<a id="team-preview"></a>

**Chạy cùng cấu hình với nhóm trên Git Bash.** Với máy mới, tạo môi trường Python 3.13 và cài phụ thuộc theo [hướng dẫn encoder](../../docs/HUNG_ENCODER.md). Các tệp sinh trên máy nằm ngoài Git. Trước khi chạy, kiểm tra các đường dẫn sau trong `services/ai`.

- `artifacts/releases/encoders/` chứa MiniLM đúng revision theo hướng dẫn encoder.
- `artifacts/team/` chứa gói ý định đã khóa của nhóm, gồm `split.json` và thư mục `tuned/`. Lấy gói từ người giữ bản khóa. Chỉ khôi phục bộ dữ liệu chưa đủ để nạp M3.
- `artifacts/releases/specialty/v2/` chứa mô hình chuyên khoa và danh sách cụm từ. Nếu thiếu, xem [cách tạo gói chuyên khoa](../../training/README.md#svm2).
- `artifacts/demo/faq/` cần hai tệp do người phụ trách FAQ cung cấp riêng là `drafts.json` và `validation-rank-margin-v3.json`. Không cần chuyển tập kiểm thử hoặc tệp môi trường.

```bash
cd "$(git rev-parse --show-toplevel)/services/ai" &&
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 ./.venv/Scripts/python.exe -X utf8 -m training.preview_chat --team --trace
```

Kiểm tra dòng đầu có `M3-team` và `hybrid`. Mỗi người thử cách hỏi của mình với dữ liệu giả. Khi gặp lỗi, ghi lại các lượt từ `/new`, phản hồi kèm dòng trace và kết quả mong đợi. Chương trình không lưu phiên sau khi thoát.

**Thử bằng luật M0.** Nếu đã có encoder và hai tệp FAQ nhưng thiếu gói ý định hoặc chuyên khoa, có thể chạy lệnh dưới đây.

Để thử đặt câu hỏi tìm lịch rồi bổ sung ngày, giờ và hỏi chen FAQ, dùng [preview_chat](../../training/preview_chat.py). Lệnh cần cùng báo cáo FAQ và trọng số cục bộ như phần thử FAQ bên dưới.

```bash
cd "$(git rev-parse --show-toplevel)/services/ai" &&
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1 \
  ./.venv/Scripts/python.exe -X utf8 -m training.preview_chat
```

Nhập lần lượt từng câu sau, chờ câu trả lời rồi nhập câu tiếp.

```text
Mình muốn đặt lịch khám mắt, còn lịch nào ko?
Ngày mai sau 17h dưới 300k
Quầy thu ngân nằm ở đâu?
Chọn lịch thứ hai
```

Bản thử dùng `Dialogue`, bộ lọc, xếp hạng và kiểm tra lại lịch của ứng dụng. Lịch mô phỏng có 9 khoa, phí 280.000 đồng, trong bảy ngày bắt đầu từ ngày mai theo giờ Việt Nam lúc mở chương trình. Chọn thẻ kết thúc ở bước chuyển sang đặt lịch, chưa tạo lịch hẹn. `/new` bắt đầu phiên mới, `/help` xem hướng dẫn và `/exit` thoát.

Khi đã xác định dịch vụ mà người dùng chưa nêu ngày, terminal tự tra ngày gần nhất có giờ phù hợp. Thêm `--ask-date` để dùng lại cách hỏi ngày trước khi tra. Nếu đã nêu ngày cụ thể và ngày đó hết chỗ, bot chỉ gợi ý ngày sau. Nhập “ngày khác” để xem hoặc “ngày nào cũng được” để tìm lại từ đầu tuần mô phỏng.

Thử “Tìm lịch khám mắt”, “Còn giờ nào khác không?”, “Cho mình xem lại mấy lịch lúc nãy”, “Chiều mai”, “17:20”. Nếu giờ nhập không có trên các thẻ hiện tại, bot có thể gợi ý giờ gần nhất theo điều kiện đã chọn. Nhập lại giờ trên thẻ để chọn. Buổi sáng kết thúc trước 12 giờ, buổi chiều từ 12 giờ đến trước 18 giờ, buổi tối từ 18 giờ. Nhập “bỏ giới hạn giờ” để xem cả ngày. Chức năng duyệt lịch này chỉ áp dụng cho terminal.

Khi đã có danh sách thẻ, có thể chọn bằng `17:00 đi`, `17:00`, `giờ cuối cùng nhé` hoặc dán nguyên một dòng lịch. Giờ phải khớp đúng một thẻ trong danh sách hiện tại. Nếu nhiều bác sĩ cùng giờ, chọn theo số thứ tự. Câu có thêm điều kiện như `sau 17h` tiếp tục là yêu cầu lọc lịch. Mỗi lựa chọn đều đi qua bước kiểm tra lại giá và chỗ.

Mặc định dùng luật ý định M0 và FAQ nháp Hybrid/MiniLM. Sau khi [huấn luyện bộ ý định v1](../../data/intents/v1/README.md), chạy từ `services/ai` trong Git Bash để thử M3 với cùng dữ liệu mô phỏng.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.preview_chat --candidate M3 --trace
```

`--candidate` chọn M1, M2 hoặc M3 trong `artifacts/intent-v1`. Dùng `--model-dir` để chọn thư mục mô hình demo khác. Với `--trace`, dòng `M3-demo` cho biết bộ phân loại được gọi. Dòng `Luật hội thoại` cho biết bộ điều phối tự xử lý lượt đó, chẳng hạn ngày ngắn sau khi hỏi ngày khám. Thử cùng một đoạn hội thoại với `--trace` và lần lượt từng mô hình để đối chiếu.

Để dùng gói ý định đã khóa trong `artifacts/team` cùng SVM 2 v2, chạy lệnh sau từ `services/ai`. Nếu đã chuẩn bị dữ liệu chuyên khoa v2 nhưng thiếu `artifacts/releases/specialty/v2/specialty-model.json`, chạy `./.venv/Scripts/python.exe -X utf8 -m training.train_specialty` trước.

```bash
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 ./.venv/Scripts/python.exe -X utf8 -m training.preview_chat --team --trace
```

`--team` dùng riêng, không kèm `--candidate` hoặc `--model-dir`. Dòng `M3-team` cho biết M3 của nhóm đã xử lý lượt đó. Dòng `SVM 2` xuất hiện khi cần phân loại một cụm từ được phép gợi ý khoa. Thử lần lượt “Tìm lịch khám xương khớp”, “đúng”, “khám cơ xương khớp”, “ngày mai”, “Quầy thu ngân nằm ở đâu?” và “giờ cuối cùng nhé”. Các chế độ demo còn lại dùng bảng tên khoa mẫu.

Khi bạn đã nêu rõ nhu cầu tìm lịch và tên dịch vụ đang hoạt động trong danh mục, chương trình xử lý yêu cầu đặt khám kể cả có kèm mô tả triệu chứng. Các câu hỏi chẩn đoán, thuốc, khẩn cấp hoặc chỉ nêu triệu chứng vẫn đi qua phản hồi an toàn.

Sau câu hỏi ngày khám, có thể nhập `21/05` hoặc `Ngày 21/05 nhé`. Nếu ngày không ghi năm đã qua trong năm hiện tại, chương trình yêu cầu nhập rõ năm, ví dụ `02/01/2027` khi đang ở cuối năm 2026.

FAQ nháp được đọc qua callback và giữ điều kiện tìm lịch khi hỏi chen. Khi hiện nhiều chủ đề, nhập ngay lệnh tương ứng như `/faq a` hoặc `/faq b`. Lệnh chỉ đọc bản nháp đang hiển thị, không gửi lựa chọn thẻ lịch. Một lượt mới hoặc `/new` xóa các lựa chọn cũ. Câu tự do vẫn được tra độc lập. Toàn bộ phiên chỉ nằm trong bộ nhớ của chương trình.

### Thử bản nháp

Nếu máy đã có báo cáo `validation-rank-margin-v3.json` và trọng số cục bộ, chạy lệnh sau. Nhấn Enter khi dòng trống để thoát.

```bash
cd "$(git rev-parse --show-toplevel)/services/ai" &&
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1 \
  ./.venv/Scripts/python.exe -X utf8 -m training.preview_faq
```

Khi được hỏi lại, dùng lệnh `/faq a`, `/faq b` hoặc `/faq c` nếu có trong danh sách. Các câu tự do được tra độc lập. Công cụ chỉ in ra terminal và không lưu phiên, ghi Neon hay đưa bản nháp lên Web. Chỉ dùng câu mô phỏng. Có thể truyền câu hỏi ngay sau tên module.

Để tạo lại báo cáo trên máy khác, chuẩn bị [trọng số PyTorch và ONNX](../../docs/HUNG_ENCODER.md), sau đó chạy các lệnh sau. Nếu đã có `drafts.json` và `validation.json`, bỏ qua `prepare_faq` vì bước này đọc cả tập kiểm thử để rà trùng. Bước hiệu chỉnh chỉ dùng 48 tài liệu cùng 60 câu hiệu chỉnh. Nếu tệp báo cáo đã tồn tại, dùng tên mới và truyền cùng đường dẫn qua `--report` khi thử.

```bash
py=./.venv/Scripts/python.exe
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1
# Chỉ chuẩn bị khi được phép đọc cả ba tập và máy chưa có dữ liệu.
# "$py" -X utf8 -m training.prepare_faq --demo
"$py" -X utf8 -m training.calibrate_faq --demo --output artifacts/demo/faq/validation-rank-margin-v3.json
"$py" -X utf8 -m training.preview_faq "Quầy thu ngân nằm ở đâu?"
```

### Tạo gói đã duyệt

[Công cụ đóng gói](../../training/release_faq.py) nhận ba tệp JSON riêng. Các tên đường dẫn bên dưới là ví dụ. Người duyệt cần xác nhận nguồn, nội dung, thời hạn và họ câu trước khi cung cấp các tệp. Không đổi hàng loạt trạng thái bản nháp để chạy lệnh.

| Đầu vào | Yêu cầu |
| --- | --- |
| `snapshot.json` | Bản xuất [FAQVersion](faq.py) từ [quy trình duyệt](../../docs/HUNG_HANDOFF.md#faq), trạng thái `APPROVED`, cùng cơ sở, có 48 mã hiệu lực tại mốc đánh giá. |
| `validation.json` | Mảng [Case](../../training/eval_faq.py) đã duyệt, `status=approved`, gồm 48 câu có đích, 6 mơ hồ và 6 ngoài phạm vi. |
| `test.json` | Chỉ đưa vào bước chấm sau khi khóa. Có 96 phần tử gồm `id`, `faq_id`, `query`, `source` và `status=approved`, hai câu cho mỗi mã. |

Đặt `$facility` theo mã của Catalog và `$at` theo thời điểm ISO 8601 có múi giờ. Dùng mã phiên bản mới cho mỗi lần tạo. Ví dụ sau dùng thư mục ứng viên tách khỏi thư mục đang phục vụ.

```bash
py=./.venv/Scripts/python.exe
dir=artifacts/reviewed
version=faq-v1
root=artifacts/candidates
"$py" -X utf8 -m training.release_faq build \
  --source "$dir/snapshot.json" --validation "$dir/validation.json" \
  --facility "$facility" --at "$at" --version "$version" --root "$root"
```

Lệnh chạy lại hiệu chỉnh, tạo hai chỉ mục, đọc lại cả ba phương pháp và kiểm tra hạng đáp án, quyết định cùng tập mã được chọn trên 60 câu. Khi đạt, thư mục `$root/faq/$version` có `bm25.json`, `minilm.json`, `thresholds.json`, `calibration.json` và `manifest.json`. Thư mục cũ được giữ nguyên. Lệnh không đổi phiên bản đang hoạt động.

### Chấm độc lập

Lưu manifest cùng mã commit trước khi mở tập kiểm thử. Sau khi nhóm xác nhận cấu hình, chấm bằng chính thư mục đó.

```bash
"$py" -X utf8 -m training.release_faq score \
  --source "$dir/snapshot.json" --validation "$dir/validation.json" \
  --folder "$root/faq/$version" --test "$dir/test.json" --output "$dir/results-$version.json"
```

Lệnh kiểm tra mã băm, đối chiếu trùng mã và văn bản sau khi chuẩn hóa, đọc chỉ mục đã khóa và ghi kết quả của cả ba phương pháp. Lỗi truy xuất vẫn tính vào mẫu số và làm lệnh trả mã lỗi. Thời gian ở bước này gồm lọc phiên bản trên bản chụp trong bộ nhớ. Không điều chỉnh tham số theo 96 câu. Kiểm tra tự động không phát hiện hết câu cùng nghĩa.

Khi triển khai, nhóm cần dùng cùng mã FAQ trong registry và `AI_FAQ_VERSION`, cùng cơ sở, phiên bản encoder, thư mục `AI_RELEASE_DIR/faq/<version>` và nội dung đã duyệt trong PostgreSQL. Xem [thỏa thuận tích hợp](../../docs/THONG_NHAT_TICH_HOP.md).

[FAQSource](source.py) đọc lại các bản đã duyệt theo cơ sở ở mỗi lượt, kể cả bản sắp áp dụng. Khi kiểm tra `ready`, đối chiếu mã bộ và nội dung đang có hiệu lực. Xem [cách nhập, thu hồi và xuất bản chụp](../../docs/HUNG_HANDOFF.md#faq).

`FAQAdapter.lookup(text, cid, pending=...)` trả kết quả có cấu trúc cho bên quản lý hội thoại. Chỉ khi gặp `ENCODER_UNAVAILABLE`, adapter mới xét bộ BM25 dự phòng có ngưỡng riêng, đúng bộ và nội dung, cùng hai điều kiện `bm25_verified=True` và `encoder_independent=True`. Mặc định cả hai tắt. Việc đo trực tiếp trên từng chỉ mục giữ nguyên lỗi của phương pháp đang đo.

Hưng phụ trách [xếp hạng BM25](faq.py) và [tìm kiếm ngữ nghĩa bằng MiniLM](minilm.py). Hai phương pháp chỉ xếp hạng nội dung đã duyệt, đúng cơ sở và còn hiệu lực. Bước quyết định trả lời hay hỏi lại được thực hiện sau khi hiệu chỉnh ngưỡng.

So sánh BM25 với độ tương đồng cosine của vector MiniLM trên cùng 48 mục và 96 truy vấn đánh giá. Đo Recall@3, MRR và thời gian truy xuất. Mỗi truy vấn có một mã FAQ đúng. Không đưa câu kiểm tra vào chỉ mục. Xem [cách chia dữ liệu](../../data/).

## Giai đoạn 5.1–5.2 · Tách dữ liệu và xếp hạng BM25 ngoại tuyến

Chạy bằng Git Bash từ `services/ai`. Các lệnh sau không kết nối database, không tải mô hình và không thay đổi bản nháp.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.prepare_faq --demo
./.venv/Scripts/python.exe -X utf8 -m pytest tests/test_faq.py -q
```

[prepare_faq.py](../../training/prepare_faq.py) đọc các CSV của Huy, Quân và Hưng. Lệnh không có `--demo` chỉ kiểm tra dữ liệu. Có `--demo` thì ghi ba tệp riêng trong `artifacts/demo/faq/`.

| Tệp | Dữ liệu | Phạm vi |
| --- | --- | --- |
| `drafts.json` | 48 mục, giữ nguồn và trạng thái chờ duyệt | Rà nội dung. Chưa đủ điều kiện phát hành. |
| `test.json` | 96 truy vấn, mỗi mã có hai câu | Chỉ chấm sau khi khóa cấu hình. |
| `validation.json` | 48 câu có đích, 6 câu cần hỏi lại và 6 câu ngoài phạm vi | Dùng riêng cho hiệu chỉnh. |

Hai cột `query_1`, `query_2` ở bản Huy và Quân được tách khỏi câu hỏi chuẩn. Bước kiểm tra trùng đối chiếu văn bản sau khi bỏ dấu, không thay đổi câu gốc. Kiểm tra tự động chưa xác nhận được các câu gần nghĩa. Không tự gán cơ sở, người duyệt hoặc thời hạn cho mục còn thiếu.

## Giai đoạn 5.3 · MiniLM ngoại tuyến

Khi đã chuẩn bị [trọng số PyTorch](../../docs/HUNG_ENCODER.md), chạy riêng kiểm thử với MiniLM thật trên hai FAQ giả lập. Bài kiểm tra dùng hai cách diễn đạt khác câu hỏi chuẩn cho cả MiniLM và Hybrid, đồng thời kiểm tra giới hạn 128 token của MiniLM, tính cả token đặc biệt.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 AI_TEST_REAL_ENCODER=1 \
  ./.venv/Scripts/python.exe -X utf8 -m pytest tests/test_faq.py -k real_minilm -q
```

## Giai đoạn 5.4 · Hybrid RRF

[HybridIndex](hybrid.py) dùng lại hai chỉ mục BM25 và MiniLM. Khi khởi tạo, module đối chiếu mã bộ FAQ, tập mã phiên bản, mã FAQ, cơ sở và mã băm nội dung, kể cả bản đã duyệt cho kỳ sau. Nếu có chênh lệch, cần tạo lại hai chỉ mục từ cùng bản xuất. Mỗi lượt tra chỉ đọc danh sách phiên bản hiện hành một lần và đưa cùng dữ liệu vào hai phương pháp.

```python
from app.retrieval.hybrid import HybridIndex

hybrid = HybridIndex(bm25, minilm, k=60)
result = hybrid.rank(query, facility=facility, at=now, current=versions)
```

Với mỗi mã FAQ, cộng `1 / (k + vị trí)` cho từng danh sách có mã đó. Vị trí bắt đầu từ 1. Nếu BM25 không khớp từ nào, chỉ MiniLM đóng góp điểm. Nếu nguồn mất kết nối hoặc MiniLM gặp lỗi, Hybrid trả trạng thái lỗi và danh sách rỗng. Mỗi mã chỉ xuất hiện một lần trong kết quả, các mã bằng điểm được sắp theo thứ tự mã FAQ.

Ví dụ với `k = 60`, một FAQ đứng thứ hai ở cả hai danh sách có điểm `2 / 62`, cao hơn FAQ đứng thứ nhất ở một bên và thứ tư ở bên kia với `1 / 61 + 1 / 64`.

Giá trị khởi đầu `k = 60` lấy theo [Cormack, Clarke và Büttcher, SIGIR 2009](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf). Chọn tham số cuối cùng trên 60 câu hiệu chỉnh trước khi đo 96 câu kiểm thử. Điểm RRF chỉ phản ánh thứ hạng. Khi BM25 không có kết quả, ứng viên đầu của MiniLM luôn nhận `1 / (k + 1)` dù cosine thấp. Cần kiểm tra tình huống này khi hiệu chỉnh quyết định trả lời.

Kiểm tra công thức, xử lý đồng điểm, chuyển phiên bản và lỗi bằng dữ liệu giả lập, không cần trọng số.

```bash
./.venv/Scripts/python.exe -X utf8 -m pytest tests/test_faq.py -k hybrid -q
```

## Tạo chỉ mục ứng viên khi có nội dung đã duyệt

[index_faq.py](../../training/index_faq.py) đọc một mảng JSON theo [FAQVersion](faq.py). Mỗi mục cần `faq_code`, `version_id` (UUID), `facility_code`, `question`, `answer`, `source_ref`, `status` và `valid_from`. Thời điểm có múi giờ. Có thể bỏ `valid_to` nếu chưa ấn định hạn. Bản `APPROVED` cần thêm `approved_by` (UUID) và `approved_at`. Dùng mã phiên bản nội dung từ [lược đồ FAQ](../../docs/HUNG_DB_3NF.md), không tự gán thông tin duyệt cho bản nháp.

Khi có `data/faq.json` đúng định dạng, có thể tạo tệp mới như sau. Thay `faq-v1` bằng mã bộ FAQ tương ứng. Lệnh không ghi đè tệp đã có.

```bash
./.venv/Scripts/python.exe -X utf8 -m training.index_faq \
  --faq-version faq-v1 --output artifacts/releases/faq/faq-v1/bm25.json
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  ./.venv/Scripts/python.exe -X utf8 -m training.index_faq --method minilm \
  --faq-version faq-v1 --output artifacts/releases/faq/faq-v1/minilm.json
```

Chạy hai lệnh trên cùng bản xuất dữ liệu. Chỉ bản `APPROVED` được nạp, kể cả bản đã duyệt trước cho kỳ kế tiếp. Mỗi tài liệu dùng câu hỏi chuẩn và câu trả lời. Không có trường cho truy vấn đánh giá. Khi nạp, gọi `BM25Index.load(payload, expected_version=...)` hoặc `MiniLMIndex.load(payload, expected_version=...)` với nội dung tệp dạng bytes và mã bộ mong đợi.

MiniLM dùng [encoder chung](../ml/encoder.py). Nếu câu hỏi chuẩn ghép với câu trả lời vượt giới hạn token, lệnh dừng và báo mã FAQ để tránh mất nội dung. Khi nạp lại, kiểm tra cấu hình mô hình, mã sửa đổi, phiên bản tiền xử lý và từng vector 384 chiều hữu hạn đã chuẩn hóa L2.

## Cách tra và đọc kết quả

Gọi `index.rank(query, facility=..., at=..., current=...)` với thời điểm có múi giờ và danh sách phiên bản vừa xác minh. Phần kết nối nguồn do bên gọi cung cấp. [Kiểm thử ngoại tuyến](../../tests/test_faq.py) dùng dữ liệu giả lập độc lập với ba tệp demo.

1. Chỉ giữ bản đã duyệt, đúng cơ sở và còn hiệu lực tại `valid_from <= at < valid_to` nếu có ngày kết thúc. Kiểm tra lại mã phiên bản và nội dung. Bản cũ có thể được rút ngắn thời hạn khi duyệt bản kế tiếp.
2. Cả hai dùng [normalize của nhóm](../nlu/features.py) để giữ dấu, phủ định, viết tắt và toán tử giá. Khi bằng điểm, sắp theo mã FAQ để tái lập kết quả.
3. BM25 tách theo nhóm ký tự từ và toán tử. Mỗi từ truy vấn tính một lần. Tần suất trong tài liệu vẫn tính đủ. Tính độ hiếm của từ và độ dài trung bình trên riêng tập đủ điều kiện. Dùng `k1 = 1.2`, `b = 0.75` và công thức IDF tham khảo [Apache Lucene BM25Similarity](https://lucene.apache.org/core/9_12_3/core/org/apache/lucene/search/similarities/BM25Similarity.html).
4. MiniLM chỉ mã hóa truy vấn tại thời điểm tra. Tính cosine bằng tích vô hướng giữa các vector đã chuẩn hóa L2. Giữ cả điểm âm và điểm 0 để có thứ hạng đầy đủ cho bước đánh giá.

| Trạng thái nội bộ | Ý nghĩa |
| --- | --- |
| `RANKED` | Có ứng viên. Mỗi mã xuất hiện một lần, kèm phiên bản, nội dung và nguồn hiện hành. Chưa quyết định trả lời. |
| `NO_MATCH` | Nguồn đã xác minh nhưng không có bản hợp lệ, truy vấn không có từ hoặc toán tử, hoặc BM25 không khớp từ nào. |
| `DATA_UNAVAILABLE` | Bên gọi báo lỗi nguồn bằng `current=None`, có nhiều bản cùng hiệu lực cho một mã, hoặc chỉ mục thiếu hay sai nội dung đang hiệu lực. Tạm dừng toàn bộ lượt xếp hạng để tránh chọn nhầm từ danh sách thiếu. |
| `ENCODER_UNAVAILABLE` | MiniLM gặp lỗi. Ghi nhận riêng khi đo, không dùng điểm BM25 thay thế. |
| `QUERY_TOO_LONG` | Không thể tạo các đoạn hợp lệ trong ngân sách token. Không đưa văn bản bị cắt vào mô hình. |

## Giai đoạn 5.5 · Trả lời, hỏi lại và báo thiếu căn cứ

[FAQSearch](decision.py) nhận một chỉ mục và một bộ ngưỡng `Thresholds` ứng với đúng `method` và `faq_version`. Cần truyền rõ `min_score` và `min_gap`. Hybrid còn yêu cầu `rrf_k` khớp chỉ mục và `min_cosine` để kiểm tra mức tương đồng ngữ nghĩa của ứng viên. Các giá trị trong kiểm thử chỉ dành cho dữ liệu giả lập. Chưa có ngưỡng vận hành cho bộ 48 FAQ. Khi có dữ liệu đã duyệt, chọn ngưỡng trên 60 câu hiệu chỉnh và khóa cấu hình trước khi đo 96 câu kiểm thử.

| Kết quả nội bộ | Điều kiện và nội dung trả về |
| --- | --- |
| `ANSWER` | Ứng viên đầu đạt ngưỡng và là ứng viên duy nhất hoặc hơn ứng viên kế tiếp ít nhất `min_gap`. Trường `answer` chứa phiên bản vừa xác minh, gồm mã, nội dung và nguồn. |
| `CLARIFY` | Ít nhất hai ứng viên đạt ngưỡng và cách điểm đầu dưới `min_gap`. Trường `question` gợi ý tối đa ba câu hỏi chuẩn, `pending` giữ các chủ đề đủ điều kiện, không lưu đáp án. |
| `NO_MATCH` | Không có ứng viên, điểm đầu quá thấp, hoặc điểm sát nhau nhưng chỉ một chủ đề đủ căn cứ để gợi ý. Cũng áp dụng khi ngữ cảnh cũ không còn hợp lệ. |
| `DATA_UNAVAILABLE`, `ENCODER_UNAVAILABLE`, `QUERY_TOO_LONG` | Giữ nguyên trạng thái từ bước xếp hạng. Tách lỗi nguồn và lỗi encoder khỏi trường hợp thiếu căn cứ. |

Ví dụ kiểm thử hai lượt với `search` đã cấu hình và hai lần đọc nguồn riêng biệt.

```python
first = search.ask("Quầy ở đâu?", facility="A", at=t1, current=versions_at_t1)
if first.status == "CLARIFY":
    second = search.ask(
        "Thu phí", facility="A", at=t2, current=versions_at_t2, pending=first.pending
    )
```

Chỉ truyền `pending` cho lượt làm rõ cùng phiên. Bỏ ngữ cảnh khi đổi chủ đề hoặc bắt đầu phiên mới. Module tính điểm trên toàn bộ FAQ hợp lệ, rồi kiểm tra ứng viên đầu có thuộc các chủ đề đang chờ hay không. Nếu đổi cơ sở, đổi bộ FAQ hoặc có chủ đề hết hiệu lực, cần tra mới. Không tự chọn chủ đề còn lại sau khi thu hồi.

### Giới hạn tích hợp

[FAQAdapter](adapter.py) giữ chữ ký bất đồng bộ `faq(text, intent, slots, cid)` của [bộ điều phối](../dialogue/interrupt.py). Bên gọi cung cấp hàm bất đồng bộ `load_current(facility, cid)` đọc phiên bản hiện hành cho từng lượt. Adapter không chỉnh điều kiện tìm lịch. [Mẫu phản hồi](../response/templates.py) ghép đáp án với nguồn và mã FAQ. Khi nguồn hoặc encoder lỗi, adapter báo `ConnectionError` để bộ điều phối xử lý gián đoạn.

Hiện bộ điều phối coi mọi chuỗi trả về là `RETRIEVE_FAQ`, kể cả câu hỏi làm rõ, và coi `None` của `NO_MATCH` là `DATA_UNAVAILABLE`. Chưa nối adapter vào dịch vụ. Cần thống nhất với Quân cách chuyển trạng thái có cấu trúc, lưu `pending` theo phiên và nhận biết đúng lỗi nguồn cho nút “Tra lại”. Không dùng mã tương quan `cid` để lưu phiên.

Kiểm thử riêng quyết định và hỏi chen bằng dữ liệu giả lập, không cần kết nối cơ sở dữ liệu.

```bash
./.venv/Scripts/python.exe -X utf8 -m pytest tests/test_faq.py -k 'decision or faq_interrupt' -q
```

## Giai đoạn 5.6 · Chia đoạn truy vấn dài

[Bộ chia đoạn](chunking.py) dùng tokenizer của encoder đang chạy. Tin nhắn có tối đa 128 token kể cả token đặc biệt được giữ nguyên. Chỉ MiniLM và Hybrid cần chia truy vấn. BM25 độc lập vẫn đọc toàn bộ tin và không cần tải mô hình. Khi lập chỉ mục, giới hạn độ dài của từng FAQ vẫn được kiểm tra như ở mục 5.3.

1. Nếu tin vượt giới hạn, ưu tiên ngắt sau câu hoặc xuống dòng. Tách riêng câu hỏi trực tiếp ở đầu hoặc cuối khi có thể. Với câu quá dài, tìm tiền tố vừa ngân sách và lùi đến ranh giới từ. Nếu một từ quá dài, chia theo ký tự và tránh cắt trước dấu tổ hợp.
2. Khi phải ngắt giữa câu, kiểm tra năm từ sát chỗ cắt. Nếu gặp từ phủ định như “không”, “ko” hoặc “đừng”, ưu tiên chuyển cả cụm sang đoạn tiếp theo. Đây là quy tắc giữ văn bản liền nhau. Nó chưa xác định được người dùng đang phủ định chủ đề nào.
3. Kiểm tra lại độ dài từng đoạn rồi mã hóa chung một lô. Mỗi phần tử của `ranking.chunks` chứa vị trí `start`, `end` và kết quả riêng. Ghép các lát `query[start:end]` theo thứ tự sẽ khôi phục tin gốc. Hợp đồng một vector cho mỗi đầu vào của `encode` giữ nguyên.
4. Hybrid tính RRF giữa hai danh sách của **cùng đoạn**. Trong bảng xếp hạng chung, mỗi mã chỉ xuất hiện một lần với điểm cao nhất qua các đoạn. Khi quyết định trả lời, xét ngưỡng và khoảng cách điểm riêng từng đoạn rồi gộp theo mã FAQ. Nhiều đoạn cùng hỏi một chủ đề chỉ tạo một đáp án. Nhiều chủ đề đủ căn cứ dẫn đến `CLARIFY`, kể cả khi điểm giữa các đoạn chênh lệch lớn.

Các kiểm thử dùng dữ liệu giả lập cho câu hỏi ở cuối tin, tin thiếu dấu câu, phủ định sát ranh giới, hai chủ đề và việc giữ nguyên điều kiện tìm lịch. Lệnh `-k real_minilm` ở mục 5.3 kiểm tra thêm giới hạn token thật. Tin ngắn có nhiều ý vẫn dựa vào bước so sánh điểm của mục 5.5.

### Đo thời gian theo số đoạn

Chạy trong Git Bash tại `services/ai` với trọng số PyTorch đã chuẩn bị.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1 AI_BENCHMARK_FAQ_CHUNKS=1 \
  ./.venv/Scripts/python.exe -X utf8 -m pytest tests/test_faq.py -k chunk_latency -s -q
```

Một lần đo trên Windows CPU với ba FAQ giả lập. Truy vấn lặp từ “xe” 126 lần cho mỗi đoạn để kiểm soát độ dài. Mỗi cấu hình làm nóng 3 lượt rồi đo 20 lượt gọi `MiniLMIndex.rank`, tính cả chia đoạn, mã hóa và xếp hạng. p95 là giá trị thứ 19 khi sắp tăng.

| Số đoạn | p50 (ms) | p95 (ms) |
| ---: | ---: | ---: |
| 1 | 169,25 | 249,32 |
| 2 | 224,08 | 424,04 |
| 4 | 393,52 | 702,64 |

Các số đo chỉ phục vụ kiểm tra chi phí xử lý tin dài. Chúng chưa phản ánh thời gian phản hồi toàn API, thời gian truy cập Neon hay chất lượng truy xuất trên 48 FAQ đã duyệt.

## Giai đoạn 5.7 · Đánh giá trên 60 truy vấn hiệu chỉnh

[Công cụ đánh giá](../../training/eval_faq.py) đọc riêng `drafts.json` và `validation.json` của bước 5.1. Hai tệp cần có sẵn trong `artifacts/demo/faq/`. Lệnh dưới đây chỉ tạo báo cáo mới. Đổi tên tệp đầu ra nếu đã chạy trước đó.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1 \
  ./.venv/Scripts/python.exe -X utf8 -m training.eval_faq --demo \
  --output artifacts/demo/faq/validation-rotating-1.json
```

Chế độ `--demo` tính điểm trong bộ nhớ bằng [các hàm dùng chung](scoring.py). Mỗi mục chỉ đưa câu hỏi chuẩn và câu trả lời nháp vào phép tính. Không tạo bản ghi duyệt hoặc chỉ mục phát hành. Khi có bản xuất theo `FAQVersion`, thay `--demo` bằng `--source data/faq.json --facility <mã-cơ-sở> --at <thời-điểm-ISO-có-múi-giờ>`. Công cụ lọc theo trạng thái duyệt, cơ sở và hiệu lực, dừng nếu phiên bản xung đột hoặc không đủ đúng 48 mã tương ứng với đáp án. Có thể chỉ định tệp hiệu chỉnh bằng `--validation`.

Xem [báo cáo thử nghiệm và các ca sai](../../docs/HUNG_FAQ_VALIDATION.md). Ngưỡng trong `trials()` chỉ dùng để thăm dò hành vi trên tập hiệu chỉnh. Chưa sử dụng 96 câu kiểm thử.

## Giai đoạn 5.8 · Hiệu chỉnh và chọn ứng viên

[calibrate_faq.py](../../training/calibrate_faq.py) dùng cùng tham số đầu vào như bước 5.7 và cần cả hai bộ trọng số PyTorch và ONNX đã chuẩn bị cục bộ. Chạy từ Git Bash trong `services/ai`. Chọn đường dẫn mới nếu báo cáo đã tồn tại.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 \
  ./.venv/Scripts/python.exe -X utf8 -m training.calibrate_faq --demo \
  --output artifacts/demo/faq/calibration-1.json
```

Trong báo cáo, `candidate` là phương pháp đề xuất sau 6 lượt. `calibration.<method>.out_of_fold` tổng hợp dự đoán cho các câu giữ lại ở mỗi lượt. `methods.<method>.trial` là cấu hình thử chọn trên cả 60 câu và `methods.<method>.metrics` là kết quả chạy lại cấu hình đó. `backend_comparison` liệt kê các khác biệt giữa PyTorch và ONNX. Ngưỡng chưa được nạp tự động vào dịch vụ. Xem [cách tính điểm, đánh đổi và các câu cần rà](../../docs/HUNG_FAQ_VALIDATION.md#giai-đoạn-58--chọn-cấu-hình-thử).
