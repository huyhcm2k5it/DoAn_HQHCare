# Thỏa thuận tích hợp AI giữa Huy, Quân và Hưng

**Mốc PR 6 · API 1.2.0**. Đọc mục liên quan trước khi đổi tên trường, nhãn, đầu ra mô hình hoặc hành vi hội thoại. Tài liệu này ghi những gì mã hiện tại đã hỗ trợ và những quyết định còn mở. [Kế hoạch và phân công gốc](README.md) vẫn giữ nguyên.

Khi ghép AI, cả nhóm cập nhật [`pose.env` Huy đã gửi](../README.md#docker-ai) và giữ tệp này ngoài Git. SVM 1 đã [chọn M3](results/intent-v1/). Dùng đúng revision của MiniLM trong [cấu hình encoder](../app/ml/encoder-config.json). Việc bật SVM 2 và phát hành FAQ cần phiên bản riêng do Quân và Hưng xác nhận.

## Đổi gì thì trao đổi với ai?

| Phần định sửa | Nơi định nghĩa | Phần nhận kết quả cần kiểm tra cùng |
| --- | --- | --- |
| Trường, mã lỗi, hành động API | Huy giữ [OpenAPI](../../../contracts/http/ai.openapi.json), [schema Python](../app/schemas.py) và [JSON mẫu](../../../contracts/http/ai-examples/) | Quân kiểm tra luồng phiên và bước đặt lịch. Hưng kiểm tra [kiểu Web](../../../apps/web/src/features/chat/types.ts), widget và Envoy |
| Nhãn ý định, bộ lọc và trạng thái tìm | Huy giữ [nhận diện](../app/nlu/intent.py), [trích điều kiện](../app/nlu/slots.py), [DST](../app/dialogue/dst.py) và [lọc](../app/reco/filters.py) | Quân gọi từ [FSM](../app/dialogue/fsm.py), xử lý chuyên khoa và xếp hạng. Không phân tích câu lần nữa ở Web |
| Phiên, danh sách thẻ và chuyển trang | Quân giữ [kho phiên](../app/db/sessions.py), [kiểm tra lại lịch](../app/reco/handoff.py) và [đích đặt lịch](../../../apps/web/src/app/bookingTarget.ts) | Huy đối chiếu giá và mã Catalog. Hưng đối chiếu vị trí hiển thị, mã thẻ và callback |
| Encoder, FAQ, xác thực và phản hồi | Hưng giữ [encoder](../app/ml/encoder.py), [truy xuất](../app/retrieval/adapter.py), [Identity](../app/api/auth.py) và [phản hồi](../app/api/feedback.py) | Huy nối ở [FastAPI](../app/main.py) và [bootstrap](../app/bootstrap.py). Quân lưu trạng thái chờ làm rõ theo phiên |
| Phiên bản mô hình, dữ liệu và schema DB | Huy giữ [registry](../app/ml/registry.py). Quân điều phối [chuỗi migration](../alembic/versions/). Hưng giữ nội dung FAQ | Chốt mã phiên bản, tệp đi cùng và tác động khi khôi phục trước khi đổi |

**Cách báo thay đổi trong PR** — Ghi một dòng theo mẫu dưới đây. Nếu thay đổi API, cập nhật đặc tả, ví dụ hợp lệ và ví dụ sai cùng với bên nhận. Nếu bên nhận chưa hỗ trợ, giữ tương thích hoặc để tính năng mới mặc định tắt.

> Người đổi và người nhận · tên hàm hoặc trường · giá trị cũ → mới · một ví dụ đầu vào và đầu ra mong đợi · ảnh hưởng tới dữ liệu cũ · kiểm thử liên quan · điểm còn chờ xác nhận

## Từ Web tới FastAPI

Web gửi Bearer qua [Envoy](../../../envoy/envoy.yaml). Gateway kiểm tra JWT và bỏ tiền tố `/api/v1`. Chỉ ba POST dưới đây đi qua Gateway. AI lấy UUID từ `GET /api/v1/auth/session` của Identity, yêu cầu `PATIENT` và không nhận quyền hay chủ phiên do Web tự khai.

| Đường dẫn tại FastAPI | Dữ liệu cần khớp | Kết quả |
| --- | --- | --- |
| `POST /chat/sessions` | `locale = vi-VN` | 201, `session_id`, `expires_at`, `context_version = 0` |
| `POST /chat/sessions/{id}/messages` | `text`, `locale`, `request_id` UUID mới cho mỗi lượt, `context_version` hiện tại. Thêm `suggestion_id` khi bấm thẻ | 200, `message_id`, phiên bản tiếp theo, `intent`, `action`, `slots`, `cards`, `message`, `model_version` và thông tin phiên |
| `POST /chat/feedback` | `message_id`, `rating` là `HELPFUL` hoặc `NOT_HELPFUL`, `consent_to_review`. Chỉ gửi `correction` hoặc bật `consent_to_train` khi đã đồng ý xem xét | 201, `RECORDED` hoặc `PENDING_REVIEW`. Tin sai chủ và tin không tồn tại cùng trả 404 |

Mỗi phản hồi có `meta.correlationId` để dò lỗi. Các trường tùy chọn chưa có giá trị được bỏ khỏi JSON. Riêng `intent` có thể là `null`. Web quyết định hiển thị theo `action`. Hai GET nội bộ là `/ai/health` và `/admin/models`. Danh sách mô hình yêu cầu `STAFF` có `ADMIN` đang bật với `scopeKey = GLOBAL`.

- Gửi lại sau mất mạng dùng **cùng request_id và cùng nội dung**, kể cả phiên bản cũ. Máy chủ trả lại kết quả đã ghi. Tái dùng mã cho dữ liệu khác trả `409 REQUEST_ID_CONFLICT`. Lượt mới dựa trên trạng thái cũ trả `409 STALE_CONTEXT`.
- Phân biệt 401 thiếu hoặc sai thông tin đăng nhập, 403 sai quyền, 404 sai chủ hoặc hết phiên, 422 sai dữ liệu và 503 dịch vụ chưa sẵn sàng. Khi AI gián đoạn, giữ đường tìm lịch thủ công. Không tự gửi lại thao tác chọn sau lỗi 409.

## Hợp đồng giữa mô hình và hội thoại

**Huy → Quân.** `predict_intent(text, model)` trả nhãn, độ chênh điểm và cờ hỏi lại. [Bộ ghép hội thoại](../app/dialogue/runtime.py) chuyển cờ hỏi lại thành `None`. Không dùng độ chênh như xác suất. Tám nhãn giữ nguyên theo [quy tắc gán nhãn](../data/README.md).

| Nhãn hoặc tình huống | Hành vi hai bên phải cùng hiểu |
| --- | --- |
| `ASK_SERVICE`, `ASK_PRICE` | Đọc danh mục và giá hiệu lực từ Catalog. FAQ không quyết định giá |
| `ASK_LOCATION`, `ASK_PROCEDURE` | Tra FAQ theo cơ sở và phiên bản. Lưu các chủ đề chờ trong `dialogue_context.faq` của phiên. Câu trả lời ngắn có thể tiếp tục trong các chủ đề đó. Kiểm tra lại nội dung đã duyệt trước khi trả lời |
| `FIND_SLOT`, `UPDATE_REQUEST` | Huy trả `SlotPatch(values, clear, clarify)`. Giữ điều kiện không nhắc tới, chỉ xóa trường được yêu cầu. Hỏi lại nếu mơ hồ. Quân lấy giờ trống từ Appointment, lọc trước rồi xếp hạng tối đa ba lịch |
| `SELECT_OPTION` | Vị trí bắt đầu từ 1 trong danh sách còn hiệu lực. Khi bấm thẻ, văn bản và mã gợi ý phải cùng chỉ một thẻ. Chỉ so sánh hai lịch khi có đúng hai thẻ và kết quả duy nhất |
| `STOP_OR_RESET` | Tạm dừng giữ bộ lọc, làm lại xóa bộ lọc. Cả hai vô hiệu hóa thẻ cũ. Không hủy lịch đã đặt |

**Ví dụ nối ba phần.** Với “Tìm lịch khám mắt ngày mai sau 17h dưới 300 nghìn”, hai điều kiện trích ra trong `slots` phải có dạng

```json
{
  "time_after": {"operator": ">", "value": "17:00"},
  "max_price": {"operator": "<", "value": 300000}
}
```

Xét ngày theo giờ Việt Nam, giá theo VND nguyên. Loại lịch đúng 17 giờ và giá đúng 300.000 đồng. “Bỏ giới hạn phí” chỉ xóa `max_price`. Khi thay bộ lọc, Web thay danh sách cũ bằng kết quả mới.

**Quân ↔ Hưng.** `slot_id` xác định giờ khám, `suggestion_id` xác định thẻ tạm của phiên. Bấm thẻ thứ hai gửi “Chọn lịch thứ hai” kèm đúng `suggestion_id`. “Ko chọn lịch thứ hai”, “Chọn lịch cho ba” hay hai thẻ đồng giá khi hỏi thẻ rẻ hơn đều cần hỏi lại. Giá đổi, thẻ hết hạn hoặc hết chỗ trả `409 STALE_SUGGESTION`. Nếu nguồn chưa trả đủ, không xác nhận chuyển trang. Chỉ `HANDOFF` với đúng một thẻ đã kiểm tra lại mới mở bước 2 trên Web. Lúc này chưa giữ chỗ.

## Dữ liệu và phiên bản dùng chung

- **Bộ ý định** có 320 câu nháp mỗi người. Câu gốc và biến thể cùng `group_id`, kể cả khi đến từ hai người. Rà cả câu gần nghĩa khác mã. Giữ nguồn thật của dữ liệu, không đổi tiền tố `ai_` để vượt kiểm tra. M0–M3 dùng chung bản chia đã khóa. 672/144/144 là số lượng dự kiến, không phải bằng chứng mô hình đạt mục tiêu.
- **MiniLM** dùng một `encode(list[str])` của Hưng cho toàn tiến trình. Mỗi câu cho một hàng 384 chiều hữu hạn, chuẩn L2 bằng 1, giữ thứ tự. `AI_ENCODER_VERSION` phải khớp [revision](../app/ml/encoder-config.json) khi M3 hoặc FAQ dùng MiniLM. Trọng số cục bộ nằm ở `encoders/<revision>/pytorch/` dưới `AI_RELEASE_DIR`. SVM 2 mặc định tắt.
- **Gói FAQ** nằm dưới `AI_RELEASE_DIR/faq/<AI_FAQ_VERSION>/`. `thresholds.json` tuân theo [Thresholds](../app/retrieval/decision.py). BM25 cần `bm25.json`, MiniLM cần `minilm.json`, Hybrid cần cả hai cùng nội dung và ngưỡng riêng. Dùng `AI_FACILITY_CODE` để lọc FAQ và `AI_FACILITY_NAME` để hiển thị cùng cơ sở trên thẻ. Không tự chọn ngưỡng khi thiếu tệp.
- **Registry** kiểm tra phiên bản đang hoạt động, dấu kiểm tra của gói và mã luật, FAQ, encoder tương ứng. `model_version` trong tin nhắn là mã phát hành, ví dụ `V1`, khác với tên thuật toán `M1`. Khi đổi hoặc khôi phục phiên bản, nạp lại tiến trình với gói đồng bộ. Nếu bản đang chạy lệch bản active, health trả 503.
- **DB** dùng một chuỗi `001 → 001a → 003_models → 002_content`. Mỗi migration mới nối sau đầu hiện hành. Quân quản lý phiên, Huy quản lý mô hình, Hưng quản lý FAQ và phản hồi. Không ghi token, URL có mật khẩu, trọng số hoặc dữ liệu bệnh nhân vào Git.

## Những gì còn cần nhóm xác nhận

| Điểm còn mở | Cần trao đổi trước khi thay đổi |
| --- | --- |
| Dữ liệu dùng để báo cáo | Danh sách họ câu trùng, nguồn đã duyệt, mã bản chia và ai giữ bộ kiểm tra độc lập |
| Phát hành | Mã cơ sở khớp Catalog, phiên bản luật, encoder, FAQ đã duyệt, ngưỡng đã khóa và phiên bản mô hình thắng trên dữ liệu hợp lệ |
| Chất lượng toàn luồng | Dùng [checklist nghiệm thu](NGHIEM_THU.md) để tách 100 ca độc lập khỏi ca dùng khi sửa code. Ghi rõ khi dùng dịch vụ giả lập |

Kiểm tra một thay đổi bằng [ca chọn thẻ và phủ định](../tests/test_selection_safety.py), [ca tích hợp FastAPI và PostgreSQL](../tests/test_runtime.py), [mẫu hợp đồng](../../../contracts/http/ai-examples/) và [ca giao diện](../../../apps/web/tests/hung-ai-chat.test.tsx). Khi phát hiện hai bên hiểu khác nhau, thêm một ca thể hiện hành vi thống nhất vào cùng PR.

## Mở rộng SVM 2 v3 ngày 01/01/2027

Gói chuyên khoa mới có schema riêng, các phép biến đổi dùng chung train/runtime và hai nhãn nội bộ cần hỏi thêm hoặc ngoài phạm vi. Không thêm nhãn vào Intent hoặc endpoint chat. Settings và Compose thêm AI_SPECIALTY_SYMPTOMS_ENABLED, mặc định false. Gói v2 vẫn nạp theo cách cũ.

Context phiên có thêm navigation tùy chọn. Cần xử lý phiên navigation trước khi rollback code cũ, theo [hướng dẫn huấn luyện và rollback](../training/README.md). Không thêm bảng SQL. Luồng terminal --team có thể chọn cùng gói chuyên khoa với API, vẫn dùng lịch mô phỏng.

[Ứng viên hiện tại](results/specialty-v3/) chưa đạt điều kiện không tăng lỗi gợi ý khoa. Chưa có policy triệu chứng được duyệt. Không tự kích hoạt AI hoặc coi đây là tính năng triệu chứng đã nghiệm thu trên Web.


## Gói tương thích r4 — 01/01/2027

Xem [dữ liệu, xuất–nhập gói và rollback](MODEL_PACKAGING.md). r4 khóa tiền xử lý cùng mô hình và bổ sung ZIP chung M3/SVM 2/FAQ. Policy nghiên cứu là DRAFT, chưa kiểm định lâm sàng. AI_INTENT_VERSION chọn release đã đăng ký mà không đổi active chung. Số đo r3 giữ nguyên, r4 không train lại.
