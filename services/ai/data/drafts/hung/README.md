# Bản nháp của Hưng

Xem [quyết định của Hưng và các ca cần họp nhóm](REVIEW.md) cùng [kết quả đối chiếu bản nháp của Quân](REVIEW_QUAN.md).

Sáu tệp CSV dưới đây do AI soạn cho Hưng. Tất cả đang chờ người rà soát. Giữ nguyên nguồn `ai_draft_hung` và ghi nhận xét riêng theo mã mẫu. Khi đọc, dùng UTF-8 và trình đọc CSV để giữ nguyên dấu phẩy, dấu ngoặc kép trong nội dung.

| Tệp | Số dòng dữ liệu | Mục đích |
| --- | ---: | --- |
| [intent_examples.csv](intent_examples.csv) | 320 | Nhận diện 8 ý định |
| [specialties.csv](specialties.csv) | 52 | Nhận diện 4 chuyên khoa |
| [faq.csv](faq.csv) | 16 | Câu hỏi, trả lời và căn cứ chờ duyệt |
| [faq_test.csv](faq_test.csv) | 32 | Đánh giá truy xuất sau khi khóa cấu hình |
| [faq_validation.csv](faq_validation.csv) | 60 | Hiệu chỉnh ngưỡng và tham số xếp hạng |
| [dialogues.csv](dialogues.csv) | 33 | Đáp án dự kiến cho 79 lượt chat và 9 lần gửi góp ý |

## Truy vấn FAQ

- **Kiểm thử.** Mỗi `faq_id` của Hưng có hai cách hỏi. Khi tổng hợp, lấy thêm `query_1` và `query_2` theo `id` từ [Huy](../faq.csv) và [Quân](../quan/faq.csv) để có 96 truy vấn cho 48 FAQ. Giữ nguyên mã của từng người, kể cả cách đánh số `QD-F1`. Chỉ tính Recall@3 và MRR sau khi duyệt dữ liệu, khóa cấu hình và loại câu đã dùng để sửa hệ thống.
- **Hiệu chỉnh.** HNG-V01–48 có một đáp án đúng mỗi câu, phủ đủ 48 FAQ. HNG-V49–54 cần hỏi lại, các chủ đề có thể chọn nằm trong `candidate_ids`, ngăn bằng `|`. HNG-V55–60 nằm ngoài phạm vi kho, kỳ vọng `NO_MATCH` ở module FAQ. Hai nhóm cuối để trống `faq_id`. Toàn bộ 60 câu dùng riêng khi chọn ngưỡng và tham số RRF.
- Không đưa truy vấn hoặc lời thoại vào chỉ mục. Chưa dùng các bản nháp để công bố điểm. Khi rà nghĩa, chú ý HD-F10 nói về thẻ của trợ lý, QD-F5 nói về bảng giờ trên Web. Cả hai đều chưa giữ chỗ. HNG-F09 chỉ đường tới quầy, QD-F12 xác định người tiếp nhận.

## Cách đọc hội thoại

[dialogues.csv](dialogues.csv) dùng bốn cột đầu giống hai bản nháp còn lại. Tách từng cột `turns`, `intents`, `expected` và `states_after` bằng chuỗi ` > ` có khoảng trắng. Các phần tử cùng vị trí mô tả một lượt. Trước lượt 1 dùng `initial_state`, sau đó dùng trạng thái cuối lượt ngay trước. `null` biểu thị không gán ý định khi trả `OUT_OF_SCOPE`.

| Ca | Nội dung |
| --- | --- |
| HNG-C01–10 | Hỏi FAQ trực tiếp, gồm cả hỏi lại, nguồn lỗi, nguồn không đủ căn cứ và trở về đúng chủ đề |
| HNG-C11–25 | Hỏi chen rồi tiếp tục tìm lịch, đổi điều kiện hoặc chọn thẻ |
| HNG-C26–33 | Gửi góp ý sau khi nhận tin trả lời |

Mỗi ca có một nhóm nghiệm thu chính theo [bộ 100 hội thoại](../../../tests/README.md). Phần Hưng gồm 8 thông thường, 4 thiếu dấu hoặc lỗi gõ, 5 mơ hồ, 8 hỏi chen hoặc đổi ý, 3 ngoài phạm vi và 5 lỗi nguồn hoặc thẻ. `scenario` phân theo nhiệm vụ soạn, `category` phân theo tình huống chính. Quân cần đối chiếu với 67 ca còn lại trước khi khóa bộ chung.

### Trạng thái tìm lịch

Dùng mốc 12 giờ ngày 20/05/2027 tại Việt Nam và [bốn lịch giả lập A–D](../../../tests/README.md). `EMPTY` là phiên chưa có điều kiện. `BASE` đã chọn khoa Mắt và dịch vụ khám mắt như [mẫu giao diện](../../chat_samples/conversation.json), chưa chọn ngày. S1–S10 giữ khoa, dịch vụ đó và ngày 21/05/2027. Các mức phí khác nhau chỉ dùng thử bộ lọc.

| Trạng thái | Giờ | Phí (đồng) | Ưu tiên | Thẻ theo thứ tự |
| --- | --- | --- | --- | --- |
| S1 | > 17:00 | < 300000 | Sớm | C D |
| S2 | > 17:00 | Không giới hạn | Sớm | B C D |
| S3 | > 17:00 | < 300000 | Rẻ | D C |
| S4 | > 17:00 | Không giới hạn | Rẻ | D C B |
| S5 | >= 17:00 | < 300000 | Sớm | A C D |
| S6 | Không giới hạn | < 300000 | Sớm | A C D |
| S7 | > 17:00 | <= 300000 | Sớm | B C D |
| S8 | > 17:00 | < 280000 | Sớm | D |
| S9 | > 17:30 | < 300000 | Sớm | D |
| S10 | > 17:00 | < 250000 | Sớm | Không có |

- `S1?HNG-F01|HNG-F04` giữ điều kiện S1 và hai chủ đề để hỏi lại. Câu trả lời ngắn chọn một chủ đề rồi xóa phần sau dấu hỏi. `RETRIEVE_FAQ` kèm mã đích yêu cầu trả lời có nguồn. Giả lập nguồn đã duyệt, đúng cơ sở và còn hạn trừ ngoại lệ trong `notes`. Các tệp thật vẫn chờ duyệt.
- Khi hỏi chen, phản hồi FAQ có `cards: []`. Phiên vẫn giữ thẻ trước đó nếu còn hiệu lực. Đổi điều kiện làm thẻ cũ mất hiệu lực. `S2:2` ghi thêm `selection_index = 2`, tức thẻ C ở S2. `HANDOFF` kiểm tra lại và trả đúng một thẻ, chuyển sang bước 2 của Web, chưa giữ chỗ.
- Mỗi yêu cầu mới có `request_id` riêng. HNG-C07 và HNG-C23 cố ý lặp lời hỏi khi bấm **Tra lại**. HNG-C21 bấm cùng giờ với hai `suggestion_id` khác nhau. Lỗi `409 STALE_SUGGESTION` không tăng phiên bản ngữ cảnh. HNG-C22 kiểm tra lại chỗ của thẻ được chọn.
- Các kết quả hỏi lại nhiều lượt, phân biệt `NO_MATCH` với `DATA_UNAVAILABLE` và nút **Tra lại** là yêu cầu trong [kế hoạch](../../../docs/HUNG_AI.md). Kiểm tra CSV chưa chứng minh các luồng này đã chạy được trên dịch vụ thật.

### Góp ý

Trong 8 ca cuối, `message_id` là mã giả lập của **tin trả lời cuối cùng** thuộc `session_id`. Đọc `feedback` dưới dạng mảng JSON. Mỗi phần tử chỉ định tài khoản thử bằng `actor`. Chỉ gửi `body` tới `POST /chat/feedback` theo [hợp đồng](../../../../../contracts/http/ai-examples/README.md). Đối chiếu từng lần gửi với `feedback_expected` theo cùng thứ tự. Góp ý không tạo thêm lượt nhận diện ý định.

Các ca dùng quy ước dự kiến trả `201 RECORDED` khi chỉ ghi nhận đánh giá, `201 PENDING_REVIEW` khi có quyền rà soát và `404` khi tin thuộc bệnh nhân khác. Cần đối chiếu khi ghép API. HNG-C29–31 cố ý gửi dữ liệu sai để kiểm tra `422`, gồm chuỗi 501 ký tự ở C31. HNG-C33 gửi hai lần trên cùng một tin để kiểm tra lịch sử và rút quyền. Không xuất mẫu cho huấn luyện khi chưa đủ quyền, chưa duyệt hoặc chưa khử định danh.

## FAQ

[faq.csv](faq.csv) có 16 mục, mỗi nhóm 4 câu. Hưng rà nội dung trước khi Huy kiểm tra chéo. Cả 16 mục đều là bản nháp `ai_draft_hung` ở trạng thái `needs_review`. Chưa đưa vào chỉ mục hoặc bộ FAQ đã duyệt.

| Mã FAQ | Nhóm | Nội dung |
| --- | --- | --- |
| HNG-F01–04 | `preparation` | Giấy tờ, mã lịch đầy đủ, khai mã BHYT, biên nhận điện tử |
| HNG-F05–08 | `check_in` | Ngày tiếp nhận, phí, lịch hủy hoặc hết hạn, giữ chỗ |
| HNG-F09–12 | `location` | Quầy tiếp nhận, quầy thu ngân, khu lấy mẫu, nhà thuốc |
| HNG-F13–16 | `queue` | Vé cấp lại, người gọi lượt, vắng mặt lần đầu, quay lại sau xét nghiệm |

**Cách đọc nguồn.** Như hai CSV của Huy và Quân, `source` là đường dẫn tính từ `services/ai`, phần sau `#` là mã mục hoặc tên hàm để tra cứu. Khi chuyển sang định dạng [FAQ mẫu](../../chat_samples/faq.json), ánh xạ `source` sang `source_ref`, `draft_source` sang `source` và `draft_answer` sang `answer`. Lưu riêng 32 truy vấn đánh giá theo mã FAQ. Bốn mục `SAMPLE-*` chỉ dùng thử giao diện, không cộng vào tổng số FAQ.

**Phạm vi đề xuất.** Dùng cùng cơ sở mô phỏng và khoảng thời gian thử như mẫu giao diện, từ đầu ngày 01/01/2027 đến trước 01/01/2028, giờ Việt Nam. Phiên bản 1 và thời hạn này chờ nhóm duyệt.

### Căn cứ trong dự án

- HNG-F02–03 dựa trên thao tác ở [Lịch khám của tôi](../../../../../apps/web/src/features/appointment/pages/MyAppointments.tsx), [BRD](../../../../../docs/HQH_Care_BRD_9_Service_v5_20261017.md) BR-03 và trường tùy chọn `bhytSelfDeclared` trong [Patient](../../../../patient/src/services/manage-patient.service.js).
- HNG-F05–08 và HNG-F13–15 đối chiếu BR-13, RL-08, [UC-05.1](../../../../../docs/HQH_Care_UC_9_Service_v5_20261017.md#UC_05_1) và [xử lý hàng chờ](../../../../appointment/src/services/queue.service.js). QD-F12 trả lời câu hỏi gặp ai khi đến. HNG-F09 chỉ đường đến quầy, HNG-F14 nói về người gọi lượt sau khi tiếp nhận.
- HNG-F16 dựa trên UC-07.3 và [xử lý sự kiện VisitReturnReady](../../../../appointment/src/workers/clinical-events.worker.js). Vé quay lại sau xét nghiệm khác vé chờ lần đầu. Quy tắc không thu thêm phí khám chỉ áp dụng khi tiếp tục cùng lần khám.

### Sáu giả định Hưng đã đồng ý cho bản mô phỏng

MP-01 và MP-02 kế thừa giả định của [mẫu giao diện](../../chat_samples/README.md). Bốn giả định còn lại bổ sung cho cơ sở mô phỏng. Các mục này đều mang nhãn `simulated`.

| Mã | Đề xuất cho HQH Care |
| --- | --- |
| MP-01 | Người đi khám mang giấy tờ tùy thân và chuẩn bị mã hẹn. |
| MP-02 | Quầy tiếp nhận ở tầng trệt, bên phải khi đi vào cửa chính. |
| MP-03 | Người đã thanh toán trực tuyến có thể đến quầy mà không cần in biên nhận. Lễ tân đối chiếu phí trên hệ thống. |
| MP-04 | Quầy thu ngân ở tầng trệt, bên trái cửa chính, đối diện quầy tiếp nhận. |
| MP-05 | Từ sảnh đi thẳng đến thang máy, lên một tầng từ tầng trệt (tầng 1) rồi rẽ trái. Khu lấy mẫu ở cuối hành lang. |
| MP-06 | Nhà thuốc ở tầng trệt cạnh cửa phụ, cuối hành lang phía quầy thu ngân. |

## Câu chuyên khoa

[specialties.csv](specialties.csv) gồm **52 câu, 13 họ**, mỗi họ có bốn cách gọi cùng một dịch vụ hoặc chuyên khoa. Tệp giữ ba cột `group_id,department_code,text` theo [prepare_specialty.py](../../../training/prepare_specialty.py). Nguồn của cả 52 câu là `ai_draft_hung`, trạng thái `needs_review`. Khi rà soát, ghi riêng mã họ và câu gốc để nhận diện từng biến thể.

| Họ | Mã khoa | Chuyên khoa | Nội dung | Số câu |
| --- | --- | --- | --- | ---: |
| HNG-S01–03 | DEMO-DEP-04 | Tai Mũi Họng | Lấy ráy tai, khám amidan, khám tai mũi họng trẻ em | 12 |
| HNG-S04–06 | DEMO-DEP-05 | Mắt | Khám mi mắt, đo thị trường, kiểm tra sắc giác | 12 |
| HNG-S07–09 | DEMO-DEP-06 | Da liễu | Khám nốt ruồi, sẹo trên da, da liễu trẻ em | 12 |
| HNG-S10–13 | DEMO-DEP-07 | Tim mạch | Kiểm tra máy tạo nhịp tim, khám mạch vành, tái khám tim mạch, đo Holter huyết áp | 16 |

Hưng rà câu trùng, Huy kiểm tra chéo và xác minh mã Catalog, Quân chốt nhãn. Các tên dịch vụ là ví dụ ngôn ngữ, chưa xác nhận cơ sở có cung cấp. Khi đối chiếu, lưu ý [dữ liệu mẫu](../../../../../tools/quan/demo-dataset.js) thêm tiền tố `DEMO ` vào tên khoa. Hàm [verified_department](../../../app/nlu/departments.py) so tên sau chuẩn hóa với tên không có tiền tố đó.

Ghép thử ba bản nháp được 160 câu thuộc 40 họ. Mỗi khoa có 28 câu học, 4 câu hiệu chỉnh và 8 câu kiểm thử. Không có họ hoặc câu sau khi bỏ dấu xuất hiện ở hai tập khác nhau. Để kiểm tra lại từ `services/ai` trong Git Bash, truyền rõ ba đường dẫn vì lệnh mặc định dùng phần bổ sung của bộ demo.

```bash
./.venv/Scripts/python.exe - <<'PY'
from pathlib import Path
from training.prepare_specialty import prepare

files = ("specialties.csv", "quan/specialties.csv", "hung/specialties.csv")
parts = prepare([Path("data/drafts") / file for file in files])
assert {name: len(rows) for name, rows in parts.items()} == {"train": 112, "validation": 16, "test": 32}
print("OK", sum(map(len, parts.values())))
PY
```

## Câu ý định

[intent_examples.csv](intent_examples.csv) do AI soạn, nguồn `ai_draft_hung`, trạng thái `needs_review`. Hưng rà câu chữ và nhãn trước khi Huy kiểm tra chéo. Ghi quyết định duyệt riêng theo mã câu. Giữ nguyên nguồn theo [quy ước dữ liệu](../../README.md).

**Đủ 320 câu, 120 họ.** Mỗi nhãn gồm 10 họ hai câu và 5 họ bốn câu. Khi đọc CSV, dùng năm cột UTF-8 theo [prepare.py](../../../training/prepare.py). Một số tin nhắn có dấu phẩy nằm trong dấu ngoặc kép. Đối chiếu các câu cùng họ khi sửa, kể cả câu không dấu.

Ghép thử ba bản nháp trong bộ nhớ bằng `prepare(..., demo=True)` rồi dùng `partition(rows, seed=42)` của [split.py](../../../training/split.py). Với các mã họ hiện tại, 960 câu chia được 672 câu học, 144 câu hiệu chỉnh và 144 câu kiểm thử. Mỗi nhãn chia 84/18/18 và không có mã họ xuất hiện ở hai tập. Cần rà các họ gần nghĩa ở cuối tệp trước khi khóa dữ liệu. Lệnh `training.prepare --demo` mặc định dùng bộ mô phỏng riêng, không đọc cả ba bản nháp.

## ASK_SERVICE

40 câu hỏi về dịch vụ, chuyên khoa và bác sĩ. Các tên gọi là ví dụ ngôn ngữ. Cần tra Catalog để xác định dịch vụ thực có tại cơ sở.

| Họ `HNG-ASK_SERVICE` | Nội dung | Số câu mỗi họ |
| --- | --- | ---: |
| 01–02 | Đo nhãn áp, bác sĩ khám võng mạc | 2 |
| 03–04 | Đo nhĩ lượng, khám mũi xoang | 2 |
| 05–06 | Khám da đầu, kiểm tra móng tay | 2 |
| 07–08 | Kiểm tra van tim, bác sĩ chuyên mạch máu | 2 |
| 09–10 | Khoa Tiêu hóa, bác sĩ Ngoại tổng quát | 2 |
| 11–15 | Dịch vụ khoa Mắt, nội soi tai mũi họng, tái khám da liễu, bác sĩ Tim mạch, dịch vụ khoa Hô hấp | 4 |

Khi duyệt họ 13, kiểm tra người hỏi muốn biết có dịch vụ tái khám hay không. Câu hỏi về cách đăng ký tái khám thuộc `ASK_PROCEDURE`. Câu hỏi về giờ tái khám còn trống thuộc `FIND_SLOT`.

## ASK_PRICE

40 câu về mức thu, ngưỡng phí, chênh lệch giá và phụ thu. Các con số là ngân sách giả định của người hỏi. Giá thực tế phải lấy từ Catalog.

| Họ `HNG-ASK_PRICE` | Nội dung | Số câu mỗi họ |
| --- | --- | ---: |
| 01–02 | Giá đo nhãn áp, phí soi đáy mắt dưới 200 nghìn | 2 |
| 03–04 | Giá đo thính lực, đo nhĩ lượng có tính phí riêng không | 2 |
| 05–06 | Giá khám da đầu, khám móng tay | 2 |
| 07–08 | Giá điện tâm đồ, khám mạch máu | 2 |
| 09–10 | Giá khám Ngoại tổng quát, so sánh phí tái khám da liễu với lần đầu | 2 |
| 11–12 | Phí nội soi trong khám tai mũi họng, ngân sách 300 nghìn cho siêu âm tim | 4 |
| 13–15 | Giá khám khúc xạ, so sánh phí khám hô hấp theo tuổi, phụ thu khám nhi ngày lễ | 4 |

Khi duyệt họ 02 và 12, phân biệt hỏi số tiền có đủ với yêu cầu tìm giờ trống theo ngân sách (`FIND_SLOT`) hoặc đổi trần phí đang áp dụng (`UPDATE_REQUEST`). Ở họ 12, “có hơn 300 nghìn không” và “300k có đủ không” cùng hỏi về một ngưỡng nhưng cần trả lời có hoặc không theo hai chiều ngược nhau.

Các câu so sánh, hỏi giá trọn gói hoặc phụ thu chỉ dùng để nhận diện ý định. [Bộ xử lý hiện tại](../../../app/dialogue/interrupt.py) tra đơn giá dịch vụ. Chưa có căn cứ để khẳng định giá đã bao gồm khoản khác hoặc có phụ thu.

## ASK_LOCATION

40 câu hỏi về vị trí, số phòng, tầng, tòa nhà và đường đi. Các địa điểm là tình huống mô phỏng. Chỉ dùng nguồn đã duyệt của cơ sở để trả lời hoặc chỉ đường.

| Họ `HNG-ASK_LOCATION` | Nội dung | Số câu mỗi họ |
| --- | --- | ---: |
| 01–02 | Số phòng đo nhãn áp, tầng đặt phòng đo thính lực | 2 |
| 03–04 | Khu chờ khám nhi có ở tầng trệt không, dãy phòng soi da | 2 |
| 05–06 | Bảng gọi số khoa Tim mạch, nhà vệ sinh gần khoa Mắt | 2 |
| 07–08 | Cổng đón taxi, số quầy hoàn phí khám | 2 |
| 09–10 | Tòa nhà khoa Cơ xương khớp, lối ngắn nhất từ nhà xe máy tới sảnh chính | 2 |
| 11–12 | Đường từ quầy tiếp nhận tới khoa Tiêu hóa, lối vào khu khám hô hấp | 4 |
| 13–15 | Phòng khám khúc xạ, khu chờ lấy thuốc, bảng sơ đồ ở sảnh chính | 4 |

Họ 02 dùng “tầng mấy” và “lầu mấy” để hỏi vị trí. Họ 03 giữ nguyên “tầng trệt” vì cách đánh số tầng tùy cơ sở. Họ 08 hỏi **quầy số mấy** để nhận tiền hoàn. Hỏi số tiền được hoàn thuộc `ASK_PRICE`, còn hỏi cách làm thủ tục hoàn phí thuộc `ASK_PROCEDURE`.

## ASK_PROCEDURE

40 câu hỏi về cách làm, điều kiện và trình tự các bước. Đối chiếu theo [BRD](../../../../../docs/HQH_Care_BRD_9_Service_v5_20261017.md) và [Use Case](../../../../../docs/HQH_Care_UC_9_Service_v5_20261017.md). Mỗi hàng liệt kê chủ đề theo thứ tự mã họ.

| Họ `HNG-ASK_PROCEDURE` | Nội dung | Căn cứ | Số câu mỗi họ |
| --- | --- | --- | ---: |
| 01–03 | Xin lại OTP đăng ký, khai mã BHYT, tạo hồ sơ tại quầy khi chưa xác minh tài khoản | BR-01, BR-03, BR-12, UC-01.1, UC-01.4 | 2 |
| 04–05 | Thời hạn giữ chỗ, đặt hai khoa trùng giờ cho cùng hồ sơ | RL-04, UC-02.1 | 2 |
| 06–08 | Đổi bác sĩ, ghi lý do hủy, hạn đổi lịch online | RL-05, UC-03.1, UC-04.1 | 2 |
| 09–10 | Check-in trước ngày hẹn, xác nhận có mặt hai lần | RL-08, UC-05.1 | 2 |
| 11–12 | Xuất trình biên nhận sau thanh toán online, lỡ lượt gọi đầu tiên | BR-13, UC-05.1 | 4 |
| 13–15 | Thứ tự đóng phí và lấy mẫu, lấy lại mẫu không đạt, quay lại khám sau xét nghiệm | RL-10, RL-11, UC-07.2, UC-07.3 | 4 |

Họ 06–08 hỏi quy định cho cuộc hẹn đã đặt. Yêu cầu đổi bộ lọc khi đang tìm lịch thuộc `UPDATE_REQUEST`. Họ 13 hỏi thời điểm thanh toán trong quy trình, còn câu hỏi về số tiền thuộc `ASK_PRICE`.

Họ 11–12 là câu hỏi của bệnh nhân. UC-05.1 mô tả lễ tân đối chiếu phí và ghi nhận vắng mặt. Cần xác minh riêng việc bệnh nhân có phải trình biên nhận và cách xử lý khi lỡ lượt đầu trước khi soạn câu trả lời FAQ. Phân biệt lượt đầu với lượt quay lại sau xét nghiệm ở họ 15.

## FIND_SLOT

Mỗi câu khởi đầu một yêu cầu tìm lịch. Mốc thời gian khi thử là 12 giờ ngày 20/05/2027 theo giờ Việt Nam. Tên bác sĩ, giờ và phí là dữ liệu giả định. Không suy ra có lịch thật từ các câu này.

| Họ | Yêu cầu gốc |
| --- | --- |
| 01–02 | Nhi hôm nay sau 17 giờ, Nội ngày mai từ 17 giờ |
| 03–04 | Da liễu ngày mốt sớm nhất, Ngoại ngày 24/5 rẻ nhất |
| 05–07 | Đo thính lực ngày 25/5, đo nhãn áp thứ ba tuần sau, Tim mạch sau 9 giờ 30 thứ hai tuần tới |
| 08–10 | Tai Mũi Họng dưới 300 nghìn, Mắt tối đa 300 nghìn, Nhi đúng 9 giờ 15 ngày 26/5 |
| 11–12 | Tai Mũi Họng ngày 28/5 sau 17 giờ dưới 350 nghìn ưu tiên sớm, Da liễu thứ bảy tuần này từ 14 giờ 30 tối đa 250 nghìn |
| 13–15 | Nhi ngày mai rẻ nhất, Tim mạch ngày 27/5 từ 17 giờ tối đa 300 nghìn ưu tiên sớm, lịch bác sĩ Minh ngày 26/5 |

Đã thử [tách điều kiện](../../../app/dialogue/requests.py) và [lọc tại đúng mốc](../../../app/reco/filters.py) với nhãn đã biết. Họ 01 và 11 loại 17:00, họ 02 và 14 nhận 17:00. Họ 08 và 11 loại giá bằng ngưỡng, họ 09 và 14 nhận giá bằng ngưỡng. Họ 10 hỏi đúng một giờ cụ thể nên cần hỏi lại khi bộ lọc chỉ hỗ trợ cận dưới.

## UPDATE_REQUEST

Giả định đang tìm lịch và đã có bộ lọc. Mỗi câu cập nhật yêu cầu đang tìm, giữ những điều kiện còn phù hợp. Không thay đổi cuộc hẹn đã đặt.

| Họ | Thay đổi cần nhận ra |
| --- | --- |
| 01–03 | Từ 8 giờ 30, nhận cả mức 250 nghìn, loại mức bằng 350 nghìn |
| 04–06 | Bỏ giờ và giá nhưng giữ ngày, bỏ riêng ưu tiên, đổi sang Tim mạch |
| 07–10 | Chỉ bác sĩ Minh, sửa ngày thành 02/06/2027, chuyển sang đo thính lực, đổi sang ngày mốt và giữ bác sĩ |
| 11–13 | Từ 17 giờ 30 tối đa 320 nghìn, bỏ giờ và ưu tiên rẻ nhất trong ngày cũ, chuyển sang 29/5 sau 15 giờ |
| 14–15 | Bỏ giới hạn phí và ưu tiên sớm, đổi sang Nhi tối đa 280 nghìn và giữ giờ |

## SELECT_OPTION

Giả định mỗi họ có danh sách gợi ý riêng còn hiệu lực. Người dùng chọn một thẻ cụ thể. Ví dụ ở họ 11, danh sách mới đã thay danh sách cũ trước khi người dùng gửi tin. Nếu không xác định được duy nhất một thẻ thì cần hỏi lại. Không dùng nhãn ý định làm bằng chứng thẻ hợp lệ.

| Họ | Dấu hiệu nhận biết thẻ |
| --- | --- |
| 01–03 | Giá 300 nghìn, giờ 18:00, giờ muộn hơn trong hai thẻ cùng giá 280 nghìn |
| 04–06 | Bác sĩ Minh, thẻ ngay dưới 17:15, bác sĩ Lan lúc 10:30 |
| 07–10 | Giờ gần trưa hơn trong hai suất sáng, ngày 28/5, thẻ duy nhất dưới 250 nghìn, khám mắt lúc 16:45 |
| 11–12 | Thẻ thứ hai sau khi bỏ trần phí, thẻ đầu lúc 13:45 |
| 13–15 | Suất 14:30, thẻ thứ ba lúc 18:00, suất rẻ nhất trong các gợi ý sau 17 giờ |

## STOP_OR_RESET

Các câu chỉ tác động đến lượt tìm. Họ 03 còn yêu cầu giữ nguyên cuộc hẹn đã đặt. Không suy diễn thành hủy lịch khám.

| Họ | Ngữ cảnh |
| --- | --- |
| 01–03 | Đã có người đặt giúp, chờ lịch làm việc, dừng tìm phương án thay thế |
| 04–06 | Vượt ngân sách, trùng giờ học, đã biết giá |
| 07–08 | Xóa toàn bộ điều kiện để đổi người khám hoặc làm lại do sai khoa và dịch vụ |
| 09–11 | Chưa sắp xếp được xe, ngừng tìm lịch dự phòng, tạm dừng nhưng giữ bộ lọc |
| 12–15 | Làm lại do sai ngày và phí, dừng để hỏi người thân, dừng khi lỗi, tìm lại từ đầu sau khi hỏi giấy tờ |

## Cách viết trong tin nhắn

Giữ cách gõ tự nhiên như `ko`, `j`, `đc`, `BS`, `TMH` và cách gọi người thân như ba, bố, má, mẹ. Các cách diễn đạt cùng yêu cầu dùng chung `group_id`. Khi soạn các nhãn sau, dùng biến thể ở nhiều nhãn để tránh gắn một từ viết tắt với một ý định duy nhất. Câu ngắn như “cái j?” cần ngữ cảnh nên để kiểm thử hội thoại.

Tham khảo [ViLexNorm, bảng 6](https://aclanthology.org/2024.eacl-long.85.pdf#page=13) về cách viết trên mạng và [Phong phú danh xưng về cha mẹ](https://tuoitre.vn/giaoduc/phong-phu-danh-xung-ve-cha-me-108927184.htm) về cách gọi người thân. Các câu trong CSV được soạn riêng cho HQH Care.

<a id="chon-the"></a>

### Chọn thẻ qua tin nhắn · Chờ họp nhóm

Đã thử riêng [extract_slots](../../../app/nlu/slots.py) với nhãn `SELECT_OPTION`, sau đó chạy [bộ điều phối hội thoại](../../../app/dialogue/fsm.py) với [bộ luật M0](../../../training/rules.py). Mỗi câu được thử độc lập sau lượt `remove-price` trong [hội thoại mẫu](../../chat_samples/conversation.json), với ba thẻ lúc 17:15, 17:30 và 18:00. Người dùng gõ tin, không gửi `suggestion_id`. Bước kiểm tra lại lịch được giả lập thành công. Không gọi dịch vụ thật, giữ chỗ hay đặt lịch.

| Tin nhắn | Kết quả M0 với ba thẻ | Mong đợi để nhóm đối chiếu |
| --- | --- | --- |
| Không chọn lịch thứ hai | Hỏi lại | Không tự chọn thẻ |
| Ko chọn lịch thứ hai | `HANDOFF` thẻ 2 lúc 17:30 | Không tự chọn thẻ |
| Chọn lịch cho ba | `HANDOFF` thẻ 3 lúc 18:00 | Hỏi muốn chọn lịch nào |
| Chọn lịch thứ ba | `HANDOFF` thẻ 3 lúc 18:00 | Lấy số 3 |
| Chọn lịch thứ hai cho ba | Hỏi lại | Nhận ra số 2, “ba” là người thân |

Khi chỉ còn hai thẻ đầu, “Ko chọn lịch thứ hai” vẫn dẫn đến thẻ 2, còn “Chọn lịch cho ba” được hỏi lại vì không có thẻ 3. Khi không có thẻ, cả năm câu đều được hỏi lại.

**Điểm cần bàn.** Hàm `selection` nhận diện `khong chon` nhưng bỏ sót `ko chon` và chấp nhận `ba` đứng riêng như số 3. Nhóm cần thống nhất cách xử lý các biến thể phủ định, cụm “cho ba” và câu mơ hồ trước khi gọi `handoff`. Giữ các ca này ngoài 40 câu `ASK_SERVICE` để thử lại sau khi nhóm chốt hướng sửa.

### Các trường hợp cần thử thêm khi họp nhóm

Đã chạy riêng `interpret` với nhãn gán sẵn. Cần thử lại qua bộ điều phối và danh sách lịch thực tế trước khi kết luận về hành vi toàn hệ thống.

| Mã câu sau tiền tố `HNG-` | Quan sát cần rà |
| --- | --- |
| FIND_SLOT-05-1 | “cho bố ngày 25/5” thành “cho bo ngay 25/5” khi bỏ dấu. Bộ tách vừa báo xóa ngày vừa yêu cầu hỏi lại. |
| UPDATE_REQUEST-05-1 | “thứ tự ưu tiên” bị đọc thành “thứ tư” và sinh câu hỏi về ngày. |
| UPDATE_REQUEST-04-2 | “gỡ điều kiện về giờ và giá” chỉ xóa giờ, còn giá. |
| SELECT_OPTION-03-1, SELECT_OPTION-07-1 | “hai lịch” bị đọc thành vị trí thứ hai. Cần xét tiêu chí giờ và giá trên danh sách. |
| SELECT_OPTION-09-1 | “đúng một suất dưới 250k” bị đọc thành vị trí đầu tiên. |

## Các họ cần đối chiếu trước khi chia tập

Các cặp trong [bản Huy](../huy.csv) và [bản Quân](../quan/quan.csv) có cách diễn đạt gần nghĩa. Đề nghị nhóm rà và dùng chung mã họ khi xác nhận cùng yêu cầu gốc.

| Huy | Quân | Nội dung |
| --- | --- | --- |
| HD-ASK_SERVICE-10 | QD-ASK_SERVICE-2 | Có đo thị lực không |
| HD-ASK_SERVICE-07 | QD-ASK_SERVICE-4 | Có nhận khám tim mạch không |
| HD-ASK_SERVICE-03 | QD-ASK_SERVICE-9 | Danh sách chuyên khoa đang hoạt động |
| HD-ASK_PRICE-10 | QD-ASK_PRICE-2 | Chi phí một lần khám da |
| HD-ASK_PRICE-19 | QD-ASK_PRICE-4 | Giá khám tai mũi họng |
| HD-ASK_LOCATION-01 | QD-ASK_LOCATION-2 | Tầng của khu khám mắt |
| HD-ASK_LOCATION-06 | QD-ASK_LOCATION-4 | Đường tới khu lấy mẫu. Rà lại câu đầu của Huy vì phòng xét nghiệm có thể khác nơi lấy mẫu. |
| HD-ASK_LOCATION-10 | QD-ASK_LOCATION-9 | Vị trí quầy thu phí |
| HD-ASK_PROCEDURE-06 | QD-ASK_PROCEDURE-1 | Tạo hồ sơ cho bé và thêm người thân. Rà riêng câu hỏi về thông tin cần nhập. |
| HD-ASK_PROCEDURE-10 | QD-ASK_PROCEDURE-3 | Đổi giờ khám. Cần làm rõ Quân đang hỏi về lịch đã đặt hay chọn giờ khác trước khi đặt. |
| HD-FIND_SLOT-02, 11 | QD-FIND_SLOT-8, 1 | Sáng mai và cuối tuần. Rà từng cặp vì một bên có nêu thêm khoa. |
| HD-UPDATE_REQUEST-01, 14 | QD-UPDATE_REQUEST-4, 3 | Bỏ giới hạn phí hoặc bỏ yêu cầu về bác sĩ |
| HD-UPDATE_REQUEST-03, 04 | QD-UPDATE_REQUEST-10, 5 | Ưu tiên giá thấp hoặc giờ sớm |
| HD-SELECT_OPTION-01, 08 | QD-SELECT_OPTION-2, 3 và 8 | Chọn thẻ thứ hai hoặc thứ ba |
| HD-SELECT_OPTION-02, 20, 04 | QD-SELECT_OPTION-5, 1, 6 | Chọn thẻ đầu hoặc thẻ giữa |
| HD-STOP_OR_RESET-01, 09 | QD-STOP_OR_RESET-2, 4, 8 và 9 | Dừng lượt tìm hiện tại |
| HD-STOP_OR_RESET-03, 11, 20 | QD-STOP_OR_RESET-1, 7, 5 | Bỏ hết bộ lọc hoặc bắt đầu lượt tìm mới |

Rà thêm HNG-SELECT_OPTION-11 với các họ chọn thẻ thứ hai và HNG-STOP_OR_RESET-07, 08, 12, 15 với các họ làm lại từ đầu. Cần xét ngữ cảnh và điều kiện phân biệt khi quyết định gộp, tránh tách các biến thể cùng yêu cầu gốc giữa các tập.
