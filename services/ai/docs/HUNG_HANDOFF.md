# Bàn giao phần riêng của Hưng

**Mốc trước khi ghép nhóm.** Nhánh `hung/ai`, nền Git `3baa657` cộng các thay đổi cục bộ khi chạy thử. Commit nền chưa chứa toàn bộ mã dưới đây. Môi trường Windows x64, Core i7-1260P, Python 3.13.15, Node 24.15.0. Hợp đồng AI 1.2.0. SHA-256 của [hội thoại mẫu](../data/chat_samples/conversation.json) là `a883dc8f97e20ec2fe7bc0b88ee0a4d1ddd55ae7d57f69d350c2c083d4818b22`.

| Hạng mục | Bằng chứng | Giới hạn |
| --- | --- | --- |
| Encoder dùng chung | [Đối chiếu PyTorch và ONNX](HUNG_ENCODER.md), 384 chiều, 6 câu mẫu, Windows và Docker Linux | Đo riêng encoder, chưa đo toàn dịch vụ |
| Dữ liệu cá nhân | [Sáu CSV và phiếu rà](../data/drafts/hung/README.md), 320 câu ý định, 52 chuyên khoa, 16 FAQ, 32 câu kiểm thử, 60 câu hiệu chỉnh và 33 hội thoại | Giữ nguồn AI và `needs_review`, chờ kiểm tra chéo |
| FAQ | [Đánh giá trên 60 câu](HUNG_FAQ_VALIDATION.md), kiểm thử chuyển phiên bản, hỏi rõ, chia đoạn và dự phòng | Chưa khóa ngưỡng, chưa chấm 96 câu, chưa phát hành |
| PostgreSQL | [Thiết kế 3NF](HUNG_DB_3NF.md), kiểm tra DDL ngoại tuyến, Alembic có một head `002_content` sau `003_models` | 7 ca cần Neon test chưa chạy. Chưa ghi dữ liệu hoặc chạy migration trên máy chủ |
| Python | 280 đạt, 7 bỏ qua, 2 loại khỏi lần chạy. Ruff kiểm tra 14 tệp đạt | Chạy các tệp liệt kê bên dưới. Identity và kho dữ liệu dùng mô phỏng. PyTorch và ONNX dùng trọng số cục bộ |
| Web | 440/440 ca trong 41 tệp đạt, TypeScript và build đạt | jsdom báo giới hạn chuyển trang. Vite cảnh báo chỉ thị của thư viện và thời gian xử lý plugin. Chưa xác minh đặt lịch với dịch vụ thật |
| Gateway | Envoy kiểm tra cấu hình hợp lệ. Ba POST thiếu token đều trả 401 trong container cô lập. Compose có profile AI hợp lệ | Đường dẫn, phương thức và JWT được kiểm tra thêm từ YAML. Chưa thử token thật xuyên dịch vụ |

## Chạy lại bằng Git Bash

Từ `services/ai`, dùng môi trường đã chuẩn bị theo [hướng dẫn encoder](HUNG_ENCODER.md). Kiểm thử cấu hình gateway cần PyYAML và checkout có thư mục `envoy`. Hai ca bị loại đọc tệp kiểm thử để rà trùng dữ liệu. Không chấm điểm tập này trong lúc phát triển.

```bash
PY=./.venv/Scripts/python.exe
"$PY" -m alembic heads
"$PY" -m alembic history
AI_TEST_DATABASE_URL='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  AI_TEST_REAL_ENCODER=1 AI_BENCHMARK_FAQ_CHUNKS=1 OMP_NUM_THREADS=1 \
  "$PY" -X utf8 -m pytest -p no:cacheprovider -q --tb=short -rs \
  tests/test_auth.py tests/test_feedback.py tests/test_content_migration.py \
  tests/test_templates.py tests/test_envoy.py tests/test_api.py tests/test_faq.py \
  tests/test_eval_faq.py tests/test_encoder.py tests/test_encoder_real.py \
  tests/test_contract.py tests/test_dst.py tests/test_fsm.py tests/test_prepare_encoder.py \
  tests/test_onnx_encoder_real.py tests/test_onnx_pooling.py tests/test_benchmark_encoder.py \
  tests/test_chat_samples.py tests/test_rank.py -k "not draft_audit and not copied_from_test"
```

Từ gốc repo, dùng các tệp môi trường theo thứ tự của launcher nhóm. Lệnh Compose chỉ kiểm tra cấu hình và không in giá trị kết nối.

```bash
docker compose --env-file env/quan.env --env-file env/huy.env --env-file env/hung.env \
  -f infra/compose/compose.yaml --profile ai config --quiet
cd apps/web
npm run typecheck
npm test -- --no-fsModuleCache --maxWorkers=2
npm run build
```

## Điểm ghép với Huy và Quân

[Kiểm thử ASGI](../tests/test_auth.py) dựng ứng dụng riêng để kiểm tra xác thực và góp ý. Ứng dụng mặc định trong `app/main.py` chưa gắn các phụ thuộc này. Khi ghép, Huy quản lý vòng đời HTTP client riêng cho Identity, có timeout, địa chỉ nội bộ theo cấu hình nhóm. Quân cung cấp kho phiên, bộ xử lý lượt và các phép kiểm tra sẵn sàng còn lại. Ví dụ dưới đây minh họa chỗ truyền các đối tượng đã tạo.

```python
from app.api import feedback
from app.api.auth import Identity
from app.api.chat import ChatService
from app.db.feedback import FeedbackStore
from app.main import create_app
from app.retrieval.adapter import FAQAdapter
from app.retrieval.source import FAQSource

identity = Identity(identity_http)
source = FAQSource(engine)
faq = FAQAdapter(search, facility, source)
# Truyền faq cho bộ xử lý lượt của Quân khi khởi tạo process.
app = create_app(
    chat_service=ChatService(sessions, identity.verify_patient, process),
    verify_actor=identity.verify_actor,
    readiness=lambda: other_dependencies_ready()
    and source.ready(search, facility, expected_faq_version),
)
feedback.install(app, FeedbackStore(engine))
```

- **IA-010.** Chỉ dùng UUID do Identity xác minh. Token sai hoặc hết hạn trả 401, sai vai trò trả 403, lỗi nguồn trả 503. Tạm giới hạn danh sách mô hình toàn hệ thống ở `STAFF` có `ADMIN` bật với `scopeKey=GLOBAL`. Cần xác nhận phạm vi này với nhóm. Phần kiểm tra sẵn sàng của FAQ chỉ kiểm tra nguồn và chỉ mục. Ghép thêm trạng thái encoder, Identity và các phụ thuộc bắt buộc khi chạy thật.
- **Hội thoại.** `faq.lookup(text, cid, pending=...)` trả cả trạng thái và chủ đề chờ làm rõ. Quân lưu `pending` theo phiên. `cid` chỉ để đối chiếu yêu cầu. Callback cũ trả chuỗi hoặc `None` chưa truyền đủ trạng thái. [Widget](../../../apps/web/src/features/chat/README.md) chỉ hiện **Tra lại** khi được cấp tín hiệu lỗi nguồn riêng. Chưa suy luận nguyên nhân từ `DATA_UNAVAILABLE`.
- **Lịch.** [Mẫu giải thích](../app/response/templates.py) dùng nguyên lý do và thứ tự từ bộ xếp hạng của Quân. [Ca mẫu](../tests/test_templates.py) lọc sau 17 giờ và dưới 300 nghìn ra C, D. Bỏ trần phí ra B, C, D. B sớm hơn C 15 phút và đắt hơn 20.000 đồng. Hỏi giờ 17:15 giải thích B, hỏi thẻ thứ hai giải thích C. Khi mơ hồ phải hỏi lại. Chỉ chuyển trang khi máy chủ trả đúng một thẻ `HANDOFF` phù hợp. Widget không giữ chỗ.
- **Cần họp.** Giữ các ca “Ko chọn lịch thứ hai” và “Chọn lịch cho ba” trong [danh sách rủi ro](HUNG_AI.md#hop-nhom). Chưa sửa luật ngôn ngữ hoặc điều phối của nhóm. Huy duyệt mã Hưng, Hưng duyệt mã Quân. Chưa mở PR hoặc phát hành.

<a id="faq"></a>

## FAQ đã duyệt và vòng đời phiên bản

[Công cụ quản lý](../training/manage_faq.py) và [công cụ phản hồi](../training/review_feedback.py) dành cho người vận hành được cấp quyền. Chúng dùng `DATABASE_URL` của tiến trình. Các lệnh dưới đây là ví dụ cho giai đoạn mở lại **Neon test** sau khi xác nhận đúng đích và quyền. Không chạy với dữ liệu nháp hoặc URL dùng chung. Riêng pytest tích hợp dùng `AI_TEST_DATABASE_URL` trực tiếp và schema cô lập theo [kế hoạch kiểm tra](HUNG_DB_3NF.md).

Đầu vào là mảng JSON gồm các [FAQVersion](../app/retrieval/faq.py) trạng thái `APPROVED`, đủ người duyệt, thời điểm duyệt, cơ sở và khoảng hiệu lực. Bổ sung `group_code`, `version_no` dương và `draft_source`. Nguồn bắt đầu bằng `project:` hoặc `simulated:`. Không trộn truy vấn đánh giá vào nội dung. Các khoảng của một mã và cơ sở trong cùng tệp phải tách biệt.

```bash
"$PY" -m training.manage_faq import-approved --source "$APPROVED_JSON"
"$PY" -m training.manage_faq snapshot --facility "$FACILITY" --output "$NEW_SNAPSHOT"
"$PY" -m training.index_faq --source "$NEW_SNAPSHOT" --method bm25 --faq-version "$RELEASE" --output "$NEW_BM25"
"$PY" -m training.index_faq --source "$NEW_SNAPSHOT" --method minilm --faq-version "$RELEASE" --output "$NEW_MINILM"
```

Chỉ xuất bản chụp và tạo chỉ mục ứng viên nếu nhập thành công. Nhập lại cùng bản giữ nguyên dữ liệu. Xung đột báo vị trí phần tử và mã FAQ, hoàn tác cả đợt. Bản kế tiếp bắt đầu trong tương lai đóng khoảng đang mở của bản hiện hành. Bản đã kết thúc hoặc đã thu hồi không tự phục hồi. Khi thu hồi, lệnh `training.manage_faq revoke --version <UUID> --confirm-gap` yêu cầu xác nhận rủi ro trống lịch hiệu lực. Người duyệt quyết định bản thay thế. Không gia hạn tự động.

Mỗi lượt cần bản chụp mới từ nguồn. Mất kết nối hoặc sai nội dung so với chỉ mục thì báo gián đoạn. Chỉ bật BM25 dự phòng khi có ngưỡng riêng đã kiểm chứng trên cùng phiên bản, luồng độc lập với encoder và nguồn xác nhận được nội dung. Hai cờ của [adapter](../app/retrieval/adapter.py) mặc định tắt. Khi đo MiniLM và Hybrid, lỗi encoder được tính cho chính phương pháp đó.

## Góp ý, kiểm duyệt và xuất mẫu

POST `/chat/feedback` dùng `message_id` và chủ phiên đã xác thực. Tin sai chủ và tin không tồn tại đều trả 404. Cùng nội dung mới nhất được coi là gửi trùng. Mỗi thay đổi tạo phiên bản mới, không kế thừa quyết định duyệt. Hợp đồng chưa có mã yêu cầu cho góp ý nên cần chốt ca gửi lại bản cũ sau một lần sửa. Hai quyền xem xét và huấn luyện độc lập về mục đích, quyền huấn luyện đòi hỏi đã cho xem xét.

```bash
"$PY" -m training.review_feedback list
"$PY" -m training.review_feedback review --feedback "$FEEDBACK_ID" --reviewer "$REVIEWER_ID" \
  --decision APPROVED --reason "Đúng nhãn" --intent ASK_PROCEDURE
"$PY" -m training.review_feedback export --curated "$CURATED_JSON" --exclude "$EXCLUDED_CSV" --output "$NEW_CSV"
```

Người vận hành cung cấp UUID người duyệt qua CLI nội bộ. Quyền truy cập máy và cơ sở dữ liệu phải được kiểm soát riêng. Không ghi thông tin nhận diện vào lý do. Dùng `REJECTED` để loại. Màn hình dòng lệnh lọc bớt từ ngoài danh sách cho phép, người duyệt vẫn phải kiểm tra thủ công. Mảng JSON sau minh họa một bản viết lại, thay UUID bằng mã quyết định duyệt hiện hành.

```json
[{"review_id":"00000000-0000-0000-0000-000000000001","text":"Khi khám cần mang giấy tờ gì?","group_id":"PAPERWORK_01","deidentified":true}]
```

CSV loại trừ có cột `id,text,intent,group_id,source`. Người rà phải gán đúng họ câu và kiểm tra các cách diễn đạt tương đương. Công cụ đối chiếu họ và văn bản đã chuẩn hóa, chỉ ghi tệp mới. [Ca quyền sử dụng](../tests/test_feedback.py) cho thấy mẫu đã duyệt nhưng chỉ cho xem xét cho ra 0 dòng. Rút quyền chặn các lần xuất mới. Tệp xuất trước đó cần quản lý riêng. Không tự huấn luyện. Vòng V2 dùng tập phát triển, giữ V1 và chỉ so sánh trên bộ độc lập sau khi khóa theo [mục 8.4](HUNG_AI.md#giai-doan-8).

## H3 · Phiếu thử sau tích hợp

Chưa thử với người dùng. Dùng tài khoản giả, cùng cơ sở, cùng số bác sĩ và bốn lựa chọn cho mỗi đề. Chọn hai ngày tương lai có cùng điều kiện. Chỉ giao người tham gia nội dung ở cột giữa.

| Đề | Nhiệm vụ | Dữ liệu giả và đáp án dành cho người quan sát |
| --- | --- | --- |
| A | Tìm giờ khám mắt sớm nhất sau 17 giờ, phí dưới 300 nghìn vào ngày A. Dừng ở bước xác nhận. | 17:00, 17:15, 17:30, 18:00 lần lượt 280, 300, 280, 250 nghìn. Đúng 17:30 |
| B | Tìm giờ khám da liễu sớm nhất sau 15 giờ, phí dưới 250 nghìn vào ngày B. Dừng ở bước xác nhận. | 15:00, 15:15, 15:30, 16:00 lần lượt 230, 250, 230, 200 nghìn. Đúng 15:30 |

12 sinh viên ngoài nhóm, mỗi người làm hai lượt, tối đa 180 giây mỗi lượt. Chia đều 3 người mỗi thứ tự Web A → chat B, Web B → chat A, chat A → Web B, chat B → Web A. Dùng [phiếu trống](h3_web_vs_chat_trials.csv) với mã ẩn danh. Bấm giờ khi giao đề, ghi cả lúc chọn đúng và mở đúng bước xác nhận. Để trống mốc chưa đạt. Ghi số lần sửa, chọn sai, trợ giúp, bỏ cuộc và mã lỗi. Không lưu nội dung bệnh án hay định danh cá nhân.

Trước khi tuyển người, chốt mốc chính, quy tắc tính trợ giúp và cách tách khỏi 64 câu H1. Tính tỷ lệ đạt trên đủ 12 lượt mỗi giao diện. Với người hoàn thành cả hai, tính trung vị của từng chênh lệch thời gian chat trừ Web. Báo số cặp đủ dữ liệu. Chỉ ủng hộ H3 khi có cặp hợp lệ, trung vị âm và tỷ lệ đạt của chat ít nhất bằng Web.
