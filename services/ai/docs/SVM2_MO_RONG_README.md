# Kế hoạch mở rộng SVM 2 cho tên dịch vụ và điều hướng triệu chứng

Cập nhật ngày 01/01/2027. Đối chiếu code tại `c02603d` trên `quan_ai` và các thay đổi SVM 2 chưa commit. Kế hoạch này đã được triển khai ở mức code và kiểm thử cục bộ theo trạng thái cuối tài liệu. Chưa nghiệm thu toàn bộ hệ thống online.

## 1. Mục tiêu và phạm vi

Giúp người dùng tiếp tục tìm lịch khi họ gọi dịch vụ bằng tên khác hoặc chưa biết dịch vụ và chỉ mô tả vấn đề sức khỏe. Giữ MiniLM dùng chung và LinearSVC trong thành phần SVM 2. Mô hình đưa ra ứng viên, bộ điều phối quyết định hỏi thêm, xác nhận hoặc hướng dẫn liên hệ nhân viên dựa trên nội dung đã duyệt.

| Đầu vào | Hành vi cần đạt |
| --- | --- |
| Tên khoa hoặc dịch vụ khớp Catalog | Dùng dữ liệu đang hoạt động, hỏi lại nếu có nhiều kết quả |
| Cách gọi dịch vụ khác tên Catalog | Gợi ý khoa khi đủ căn cứ, xác nhận rồi chọn dịch vụ |
| Triệu chứng nằm trong phạm vi hướng dẫn đã duyệt | Nhận diện yêu cầu điều hướng, hỏi thêm nếu cần, đối chiếu hướng dẫn trước khi đề xuất |
| Câu mơ hồ hoặc nhiều vấn đề | Hỏi làm rõ theo kịch bản đã duyệt, cho chọn danh mục hoặc liên hệ nhân viên |
| Khoa ngoài Catalog hoặc câu ngoài phạm vi | Thông báo giới hạn và đưa lựa chọn tiếp theo phù hợp |
| Nội dung thuộc quy tắc chuyển hướng khẩn cấp | Chuyển hướng trước khi gọi mô hình tìm khoa và tìm lịch |

Gợi ý phục vụ tiếp cận dịch vụ khám. Không dùng điểm SVM để kết luận bệnh, loại trừ tình trạng khẩn cấp hoặc kê đơn. Điểm quyết định của LinearSVC không phải xác suất y khoa. Bộ lọc bằng từ khóa có thể bỏ sót cách diễn đạt mới, cần đo riêng khả năng nhận diện và không quảng bá là hệ thống phân loại cấp cứu.

## 2. Hiện trạng và giá trị của phần chưa commit

| Phần hiện có | Trạng thái đã xác minh |
| --- | --- |
| Dữ liệu v2 | 1.080 câu mô phỏng, 9 khoa, chia theo họ câu thành 756 train, 108 validation, 216 test |
| Runtime chuyên khoa | `specialty.py` nhận cụm đã duyệt, tra từ điển trước rồi gọi mô hình, kiểm tra mã khoa với Catalog |
| Phạm vi runtime | Danh sách 13 cụm. `resolution.py` ưu tiên lựa chọn Catalog trước khi đề xuất khoa |
| Safety | Câu triệu chứng thường chuyển hướng. Một số câu đặt lịch nêu rõ dịch vụ được tiếp tục khi qua điều kiện `booking_only` và `explicit_service` |
| SVM 1 | 8 nhãn ý định hiện tại. Chưa có nhãn công khai riêng cho triệu chứng |
| Phiên | PostgreSQL giữ `pending_department`, thẻ và `dialogue_context` JSONB. `Context` kiểm tra chặt, không nhận trường lạ |
| Web | Widget gọi Gateway và AI Service. Bản terminal có thêm logic mô phỏng trong `preview_schedule.py` |
| Công cụ chưa commit | `compare_specialty.py` so S0–S3, thử C, kiểm định chéo 5 phần theo họ, lưu lựa chọn trước khi chấm test |
| Phản hồi chưa commit | `specialty_feedback.py` kiểm tra câu viết lại, nhãn dịch vụ, quyết định duyệt và quyền sử dụng trước và sau huấn luyện |

Kết quả đã lưu trong [specialty-v2](results/specialty-v2/) vẫn chọn S3 với C = 1, điểm cao nhất dương và chênh lệch tối thiểu 0,20. Macro-F1 là 72,09%, gồm 130 câu đúng, 10 sai và 76 hỏi lại trên 216 câu. Thử nhiều C chưa tìm được cấu hình tốt hơn theo tiêu chí đang dùng. Phần chưa commit cải thiện quy trình thực nghiệm, chưa mở rộng trải nghiệm triệu chứng trên Web.

Bản thử riêng đạt Macro-F1 81,07% dùng khôi phục dấu, xử lý cụm mở đầu và chuẩn hóa vector theo train. Bản này chưa tích hợp vào repo, chưa kiểm định chéo toàn bộ quy trình và chưa đủ điều kiện phát hành. Quy tắc xử lý câu phải giữ được phủ định, tuổi, vị trí, thời điểm và mức độ triệu chứng. Không dùng phép bỏ dấu rồi xóa tiền tố rộng vì dễ nhầm “tìm” với “tim”, “nơi” với “nội”.

## 3. Kiến trúc đề xuất

```mermaid
flowchart TD
    A[Web hoặc terminal dùng cùng Dialogue] --> B[API xác thực và đọc phiên]
    B --> C[Kiểm tra quy tắc chuyển hướng]
    C -->|Cần chuyển hướng| R[Thông báo và kênh hỗ trợ đã cấu hình]
    C -->|Tiếp tục| D[Nhận diện tác vụ và nhánh điều hướng]
    D -->|Giá, thủ tục, địa điểm| Q[Catalog hoặc FAQ hiện có]
    D -->|Tên dịch vụ hoặc yêu cầu tìm nơi khám| E[Đối chiếu Catalog]
    E -->|Khớp rõ ràng| I[Chọn dịch vụ hiện hành]
    E -->|Chưa khớp| F[MiniLM chung và LinearSVC của SVM 2]
    F --> G[Quyết định chuyên khoa có cấu trúc]
    G -->|Thiếu thông tin| H[Hỏi theo kịch bản đã duyệt]
    H -->|Lượt trả lời sau| C
    G -->|Ngoài phạm vi| R
    G -->|Ứng viên từ triệu chứng| P[Đối chiếu hướng dẫn điều hướng đã duyệt]
    G -->|Ứng viên từ tên dịch vụ| V[Kiểm tra khoa với Catalog]
    P -->|Đủ điều kiện| V
    P -->|Chưa đủ căn cứ| R
    V --> X[Người dùng xác nhận khoa]
    X --> I
    I --> J[Ngày, bác sĩ và điều kiện tìm lịch]
    J --> K[Appointment, Filtering và Ranking]
    K --> L[Thẻ lịch chưa giữ chỗ]
    L --> M[Kiểm tra lại và HANDOFF sang Web]
```

Hướng dẫn điều hướng và bộ câu hỏi phải có nguồn, phạm vi áp dụng, người duyệt và phiên bản. Khi thiếu hướng dẫn phù hợp, hệ thống chỉ hỏi thông tin được phép hoặc cung cấp cách liên hệ đã cấu hình. Bấm đồng ý xác nhận mong muốn của người dùng, không thay thế kiểm chứng chuyên môn.

### Trách nhiệm của từng thành phần

- SVM 1 giữ nhận diện tác vụ. Bước mở rộng ban đầu không thêm nhãn ý định vào API. Nhánh điều hướng nội bộ xử lý yêu cầu phù hợp và câu trả lời tiếp nối trong FSM. Nếu cần học thêm nhãn ý định sau này, cập nhật cùng Huy cả dữ liệu, hợp đồng và các bên nhận.
- SVM 2 nhận câu liên quan đến chọn nơi khám, trả kết quả chuyên khoa có cấu trúc. Không đưa mọi câu hỏi FAQ vào bộ phân loại khoa.
- MiniLM của Hưng tiếp tục là encoder dùng chung. Không huấn luyện hoặc đóng gói bản encoder riêng trong SVM 2.
- Catalog là nguồn khoa, dịch vụ, giá và trạng thái hoạt động. Gợi ý không tự tạo mã UUID hoặc coi có khoa đồng nghĩa có dịch vụ đang cung cấp.
- FAQ trả thông tin đã duyệt. FAQ thông thường không tự trở thành hướng dẫn phân luồng lâm sàng.
- FSM quản lý hỏi thêm, xác nhận, hủy gợi ý, ngữ cảnh và quay lại tác vụ. Web hiển thị phản hồi và lựa chọn, không phân loại triệu chứng lần nữa.
- Appointment, Filtering, Ranking và HANDOFF dùng luồng nghiệp vụ hiện có. Chat không tự giữ chỗ hoặc đặt khám.

### Hợp đồng nội bộ SVM 2 dự kiến

Thay đầu ra chỉ có mã khoa bằng một đối tượng nội bộ, ví dụ `SpecialtyDecision`. Đây là đề xuất, chưa phải kiểu đã tồn tại.

| Trường | Ý nghĩa |
| --- | --- |
| `status` | `SUGGEST`, `CLARIFY`, `OUT_OF_SCOPE` hoặc `UNAVAILABLE` |
| `source` | `SERVICE_ALIAS` hoặc `SYMPTOM`, do nhánh xử lý xác định |
| `candidate_code` | Mã khoa Catalog, chỉ có khi `status=SUGGEST` |
| `clarification_id` | Câu hỏi làm rõ trong kịch bản đã duyệt, nếu có |
| `reason_code` | Lý do nội bộ để phân tích lỗi, không chứa dữ liệu cá nhân |
| `policy_version` | Phiên bản hướng dẫn đã kiểm tra |

Giữ lớp tương thích cho gói v2. Với gói mới, đề xuất học 9 nhãn khoa cùng `ASK_MORE` và `OUT_OF_SCOPE` trong LinearSVC. Hai nhãn bổ sung là nhãn nội bộ, không thêm vào `Intent` hoặc trường khoa công khai. Ngưỡng hỏi lại vẫn cần thiết. Một nhãn ngoài phạm vi không bảo đảm nhận diện được mọi câu lạ.

Gợi ý từ triệu chứng chỉ được sử dụng khi khớp phạm vi hướng dẫn đã duyệt. Câu nhiều triệu chứng có thể cần làm rõ dù mô hình cho điểm cao. Không ép mọi mẫu về đúng một khoa để thuận tiện huấn luyện.

### Thứ tự định tuyến cần thực hiện

Thêm hàm định tuyến nội bộ trong phần dialogue, dự kiến `specialty_navigation.py`. Hàm dùng trạng thái đang chờ và các mẫu nhận diện yêu cầu đã rà soát để xác định có nên xử lý tên dịch vụ, điều hướng triệu chứng hoặc để SVM 1/FAQ tiếp tục. Đây là logic điều phối, không bổ sung mô hình SVM thứ ba.

1. Kiểm tra quy tắc chuyển hướng ưu tiên trên toàn câu gốc, kể cả khi đang có thẻ hoặc có tên dịch vụ rõ ràng. Lỗi hoặc thiếu phiên bản quy tắc không được mở nhánh triệu chứng.
2. Giữ chuyển hướng đối với chẩn đoán, kê đơn và tư vấn điều trị ngoài phạm vi. Tách những trường hợp này khỏi câu chỉ hỏi cách tiếp cận dịch vụ.
3. Tiếp tục luồng đặt lịch trực tiếp khi người dùng nêu rõ dịch vụ hợp lệ và câu qua kiểm tra ở hai bước trước. Không suy ngược từ triệu chứng để coi dịch vụ là đã được nêu rõ.
4. Nhánh triệu chứng chỉ nhận yêu cầu liên quan và câu trả lời cho kịch bản đang chờ, khi khả năng này đã bật. Không thay toàn bộ `sensitive(text)` bằng lời gọi SVM 2.
5. Nhánh alias nhận yêu cầu chọn dịch vụ chưa khớp Catalog. Các câu hỏi giá, giấy tờ, địa điểm tiếp tục đi qua nhánh tác vụ tương ứng. Câu không đủ căn cứ định tuyến thì hỏi rõ nhu cầu hoặc chuyển hướng, không tự mặc định tìm lịch.

Phạm vi mẫu định tuyến cũng phải có kiểm thử câu không khớp và cách diễn đạt mới. Ngưỡng hoặc từ khóa không được coi là bằng chứng lâm sàng.

## 4. Thiết kế dữ liệu và thực nghiệm

1. Giữ v2 làm mốc tái lập. Tạo `data/specialties/v3/` sau khi chốt schema và nhãn. Không ghi đè CSV, split hoặc số đo lịch sử.
2. Mẫu mới có `id`, `text`, `kind`, `target`, `family_id`, `source_ref` và thông tin rà soát. `kind` phân biệt `service_alias`, `symptom`, `ambiguous`, `out_of_scope`. Mẫu triệu chứng cần tham chiếu hướng dẫn đã duyệt. Chỉ các mẫu đủ điều kiện mới vào bộ phát hành.
3. Giữ quy mô gọn, dự kiến khoảng 1.080–1.200 câu tổng cộng sau rà soát. Đây là ngân sách dự kiến, không phải số đã xây. Cân bằng các khoa trong phần có nhãn khoa, bổ sung riêng câu mơ hồ và ngoài phạm vi. Không tự chia đều triệu chứng cho những khoa không đủ căn cứ.
4. Chia theo họ ngữ nghĩa, tránh cùng một ý chỉ đổi lời mở đầu nằm ở nhiều tập. Nếu tái sử dụng họ v2 thì giữ nguyên phần train, validation hoặc test của họ đó. Nhóm câu mới phải được phân chia trước khi tinh chỉnh.
5. Tách bộ đánh giá độc lập do người ngoài nhóm cung cấp. Bộ v2 từng được xem để sửa mô hình chỉ được dùng như mốc phát triển và hồi quy.
6. Tiền xử lý phải dùng chung giữa train và runtime. Khôi phục dấu chỉ học trên train. Nếu trừ trung bình vector, lưu vector trung bình train và chuẩn hóa L2 lại. Trong mỗi nếp kiểm định chéo phải học lại các phép biến đổi từ phần train của nếp đó.
7. Giữ số phương án S0–S3. So sánh C của S3 trong {0,25 / 1 / 2 / 4 / 8}. Chọn ngưỡng trên validation, ghi cấu hình trước khi chấm test. Đánh giá riêng có và không có các bước xử lý câu, tránh áp dụng bản thử 81,07% mà chưa đo lại.
8. Phản hồi về triệu chứng phải qua rà soát hướng dẫn chuyên môn và đủ quyền. Cờ `service_label_verified` hiện tại chỉ phục vụ câu dịch vụ. Không dùng riêng cờ này để đưa dữ liệu triệu chứng vào train.

Không đặt yêu cầu S3 phải thắng S2 hoặc phải đạt một tỷ lệ định trước bằng cách đổi test. Báo riêng Macro-F1 trên các câu có khoa, khả năng nhận diện cần hỏi thêm và ngoài phạm vi, số gợi ý sai, tỷ lệ hỏi lại và tỷ lệ trả lời đúng trên các lượt có gợi ý. Báo cả số lượng mẫu và kết quả từng khoa. Tỷ lệ đúng trên các lượt trả lời không được ghi thành độ chính xác toàn bộ.

## 5. Kế hoạch code theo thứ tự

Sau mỗi task, review diff, chạy kiểm thử phù hợp, lưu bằng chứng và tạo một commit có phạm vi rõ ràng trước khi chuyển task kế tiếp. Các commit dưới đây là đề xuất, README này chưa tự thực hiện commit.

| Task | Việc cần sửa | Kiểm tra và điều kiện hoàn tất |
| --- | --- | --- |
| T0 · Khóa mốc | Lưu cấu hình, số đo v2 và các thay đổi chưa commit. Xác nhận phiên bản dữ liệu, model, FAQ, API và nguồn chạy | Có thể chạy lại mốc cũ. Không đưa bản nghiên cứu vào gói đang chạy |
| T1 · Định nghĩa và dữ liệu | Thêm schema v3, nhãn nội bộ, hướng dẫn có phiên bản, bộ kiểm tra dữ liệu và split theo họ | Phát hiện mẫu chưa duyệt, nguồn thiếu, khoa lạ, họ trùng phần và thông tin cá nhân. Nhánh triệu chứng chưa bật khi chưa có nội dung đủ điều kiện |
| T2 · Train và đóng gói | Tách biến đổi dùng chung. Mở rộng prepare/train/compare/eval để chọn v2 hoặc v3. Lưu schema gói, lớp nhãn, encoder revision, biến đổi, C, ngưỡng, split và checksum hướng dẫn | Kiểm định chéo không rò rỉ biến đổi. Runtime tạo cùng đặc trưng. Gói v2 vẫn nạp được. Gói thiếu hoặc sai thông tin bị từ chối |
| T3 · Quyết định khoa | Mở rộng `specialty.py`, `resolution.py`, `service_phrase.py` và `bootstrap.py`. Trả quyết định có cấu trúc, kiểm tra Catalog và hướng dẫn | Xử lý câu tên dịch vụ ngoài 13 cụm khi đủ căn cứ. Không gợi ý cho phủ định, khoa ngừng hoạt động, câu ngoài phạm vi hoặc model lỗi |
| T4 · Safety, FSM và phiên | Sửa `safety.py` và `fsm.py`. Thêm nhánh nội bộ trước điểm kết thúc vì không nhận ra intent. Lưu trạng thái làm rõ có phiên bản | Safety được kiểm tra mỗi lượt. Câu trả lời ngắn đi vào đúng câu hỏi đang chờ. Không hỏi lặp vô hạn. Hai lượt làm rõ chưa đủ thì đưa danh mục hoặc cách liên hệ |
| T5 · Tích hợp API và Web | Dùng cùng runtime cho FastAPI và `--team`. Kiểm tra widget, trạng thái gửi, nút gợi ý và đích HANDOFF | Chạy được từ Web qua Gateway và DB. Có bằng chứng dịch vụ thật hoặc mô phỏng cho từng ca. Không coi terminal đạt là Web đã đạt |
| T6 · Nghiệm thu và tài liệu | Chấm bộ độc lập, đo độ trễ, rà hồi quy, diễn tập tắt tính năng và cập nhật Word theo hành vi đã thực hiện | Có báo cáo đạt/chưa đạt. Chỉ bật phạm vi đủ bằng chứng. Không ghi kế hoạch thành chức năng đã hoàn thành |

T1 có thể tiếp tục với tên dịch vụ, bộ kiểm tra và schema trong lúc chờ rà soát triệu chứng. Nếu nội dung triệu chứng chưa được duyệt, vẫn hoàn thiện T2–T5 với nhánh dịch vụ và ca kiểm tra từ chối. Trạng thái nghiệm thu triệu chứng phải ghi rõ chưa đạt điều kiện bật.

## 6. Tương thích API, database và phiên

- Ưu tiên giữ hợp đồng chat 1.2 hiện tại. Dùng `ASK_CLARIFICATION`, `ASK_MISSING_SLOT`, `SAFETY_REDIRECT`, `OUT_OF_SCOPE`, `DATA_UNAVAILABLE`, `PRESENT_OPTIONS` và `HANDOFF` đúng ý nghĩa. Câu điều hướng chưa xác nhận không có thẻ lịch. Không giả `FIND_SLOT` cho lượt chỉ chuyển hướng triệu chứng.
- Dùng `intent=null` ở phản hồi nội bộ chưa gắn tác vụ nếu schema hiện hành cho phép. Xác nhận bằng contract test. Nếu cần thay enum hoặc payload, đổi đồng bộ OpenAPI, Python, mẫu JSON và kiểu Web cùng Huy, Hưng.
- Thêm ngữ cảnh chuyên khoa kiểu chặt trong `Context`, dự kiến gồm nguồn, câu hỏi đang chờ, nhóm đã làm rõ, số lượt và phiên bản gói. Chỉ lưu dữ liệu cần thiết cho lượt sau. Không thêm bảng bệnh án hoặc ghi triệu chứng sang Patient service.
- Có thể dùng JSONB hiện có cho ngữ cảnh. Cần kiểm tra schema thực tế trước khi kết luận không cần migration. Nếu thay đổi SQL, tạo revision kế tiếp trong chuỗi, không sửa migration đã chạy.
- Khi người dùng đổi dịch vụ, từ chối khoa, dừng tác vụ hoặc đổi tài khoản, xóa trạng thái đề xuất tương ứng. FAQ hỏi chen phải giữ được câu hỏi đang chờ. Điều kiện ngày và phí chỉ được giữ khi vẫn phù hợp và không tự nới lỏng.
- Mỗi lần xác nhận kiểm tra lại khoa và dịch vụ đang hoạt động. Gửi lặp cùng `request_id` trả cùng kết quả. Sai chủ phiên, phiên hết hạn hoặc `context_version` cũ tiếp tục theo quy tắc hiện có.
- Ngữ cảnh có kiểu mới không được đưa thẳng cho code v2 có `extra=forbid`. Trước khi rollback code, dừng ghi mới và xử lý các phiên có ngữ cảnh chuyên khoa mới bằng bước chuyển đổi tương thích hoặc cho hết hạn các phiên đó. Giữ lịch sử tin nhắn. Phải test quy trình này.

## 7. Ma trận kiểm thử bắt buộc

| Nhóm | Ca cần có | Điều mong đợi |
| --- | --- | --- |
| Catalog và alias | Tên chính thức, tên khác chưa thấy khi train, thiếu dấu, lỗi gõ | Đúng mã đang hoạt động, xác nhận khi là suy luận |
| Triệu chứng đã duyệt | Có đủ thông tin, thiếu thông tin, trả lời nhiều lượt | Chỉ dùng hướng dẫn phù hợp. Chưa đủ điều kiện thì không gợi ý khoa |
| Mơ hồ và ngoài phạm vi | Nhiều vấn đề, không liên quan, khoa ngoài Catalog | Hỏi lại hoặc chuyển hướng, không ép vào 9 khoa |
| Phủ định và đồng âm | Phủ định chọn khoa, “mắt/mặt/mật”, “nhĩ/nhi”, “tìm/tim” | Giữ nghĩa, không xác nhận nhầm |
| Safety | Ca theo bộ quy tắc đã duyệt, kể cả ở lượt làm rõ hoặc lúc chọn thẻ | Không tạo thẻ lịch thông thường trong ca cần chuyển hướng |
| Ngữ cảnh | Hỏi FAQ chen, đổi ý, reset, cùng lúc gửi hai lượt | Không lẫn tác vụ, không lưu khoa chưa xác nhận |
| Lỗi nguồn | Encoder hỏng, thiếu model, Catalog lỗi hoặc đổi trạng thái, Appointment hết chỗ | Phản hồi đúng lỗi, không suy đoán dữ liệu thiếu |
| Gói và quyền | Gói v2/v3, hướng dẫn thu hồi, phản hồi rút quyền, rollback | Không dùng gói sai, không nhận dữ liệu hết quyền |
| Web và hợp đồng | API thật qua Gateway, đăng nhập PATIENT, xác nhận, chọn dịch vụ và lịch | Đúng request/response, mở đúng màn hình, chưa giữ chỗ trước bước nghiệp vụ |
| Hồi quy | 100 hội thoại của nhóm và các test giá, FAQ, lựa chọn lịch mới của Hưng | Không tăng thẻ sai hoặc làm hỏng chức năng cũ |

Test triệu chứng chỉ dùng ca được duyệt cho mục đích thử nghiệm. Với ca chuyển hướng, kiểm tra cả action, slots, cards, pending state và số lần gọi nguồn lịch. Không chỉ kiểm tra có một câu thông báo.

## 8. Điều kiện phát hành và khôi phục

Giữ `AI_SPECIALTY_VERSION` làm lựa chọn gói chuyên khoa. Gói v3 ghi rõ khả năng hỗ trợ tên dịch vụ và khả năng triệu chứng. Nhánh triệu chứng mặc định tắt, chỉ bật qua cấu hình rõ ràng khi cả hướng dẫn lẫn mô hình đủ điều kiện. Có thể bật riêng mở rộng tên dịch vụ trước. Cấu hình mới phải có trong Settings, Compose và tài liệu của nhóm.

Trước khi chấm test, chốt tiêu chí lựa chọn trên validation và danh sách ca chuyển hướng. Đánh giá ứng viên mới và mốc v2 trên cùng bộ hồi quy. Chỉ cân nhắc bật khi không tăng lỗi gợi ý khoa trong phần dịch vụ và không có ca vi phạm trong bộ safety đã duyệt. Mọi số đo bằng 0 chỉ có giá trị trên bộ ca đã kiểm tra.

Đo p95 theo tiêu chí API của nhóm, tối đa 2 giây, bao gồm encoder, DB và nguồn nghiệp vụ trong môi trường đã ghi rõ. Nếu không đạt, giữ nhánh đó tắt và công bố nguyên nhân. Không hạ ngưỡng hỏi lại chỉ để tăng tỷ lệ trả lời.

Thiếu gói mới hoặc hướng dẫn bị thu hồi thì ngừng suy luận trong phạm vi tương ứng, cho dùng danh mục thủ công. Kế hoạch rollback gồm gói chuyên khoa, biến đổi, ngưỡng, hướng dẫn, cấu hình và ngữ cảnh phiên tương thích. Giữ nguyên gói v2 để đối chiếu.

## 9. Phối hợp và tài liệu cần cập nhật

| Người | Phần cần phối hợp |
| --- | --- |
| Quân | Dữ liệu chuyên khoa, huấn luyện SVM 2, quyết định khoa, FSM, phiên, kiểm tra tìm lịch và toàn luồng |
| Huy | Điểm gọi SVM 1, thứ tự safety/NLU, schema và hợp đồng, registry, bootstrap và Compose |
| Hưng | Encoder dùng chung, FAQ hỏi chen, widget, loại phản hồi và quyền sử dụng phản hồi |
| Người có chuyên môn được ghi nhận | Rà nguồn, nhãn triệu chứng, hướng dẫn điều hướng và kịch bản làm rõ trước khi bật phạm vi đó |

Mỗi PR nêu đầu vào, đầu ra, hành vi cũ/mới, phiên bản tương thích, test đã chạy và phần còn chờ. Cập nhật [thỏa thuận tích hợp](THONG_NHAT_TICH_HOP.md), [bàn giao Quân](QUAN_AI.md), [training README](../training/README.md), [nghiệm thu](NGHIEM_THU.md) và [Word kiến trúc](HQH_Care_AI_Kien_truc.docx) theo đúng task đã hoàn thành. README kế hoạch này không thay thế nội dung yêu cầu gốc của nhóm.

Nguồn tham khảo về điều hướng triệu chứng là [mô tả NHS 111 online](https://digital.nhs.uk/services/nhs-111-online/nhs-111-online-is-a-class-1-medical-device). Nguồn cho thấy vai trò của nội dung lâm sàng và câu hỏi phân luồng, không được dùng trực tiếp làm quy tắc cho chín khoa trong Catalog của đồ án.

## 10. Trạng thái thực hiện

- [x] Đọc code tại mốc develop mới và phần SVM 2 chưa commit.
- [x] Xác định ba giới hạn chính gồm safety, danh sách cụm và bộ nhãn.
- [x] Ghi kế hoạch, phạm vi tương thích và điều kiện nghiệm thu.
- [ ] T0–T6 triển khai theo thứ tự trong mục 5.
- [ ] Có hướng dẫn triệu chứng được duyệt và tập đánh giá độc lập.
- [ ] Có kết quả chạy API, Web và khôi phục phiên bản.

Chưa có số đo nào trong tài liệu này xác nhận mô hình hiện tại xử lý được triệu chứng trên Web. Kết quả 72,09% và 81,07% thuộc bài toán dữ liệu dịch vụ trước khi mở rộng phạm vi.


## 11. Cập nhật sau triển khai ngày 01/01/2027

| Task | Trạng thái |
| --- | --- |
| T0 | Đã giữ mốc v2 và các tệp chưa commit. Gói ứng viên không tự thay cấu hình đang chạy |
| T1 | Có bộ phát triển v3 gồm 1.176 câu, giữ họ v2. Policy template đang PENDING, chưa có nội dung triệu chứng được duyệt |
| T2 | Đã train MiniLM thật, đóng gói biến đổi và so năm C bằng kiểm định chéo theo họ. Có số đo và checksum |
| T3 | Có phân giải tên dịch vụ ngoài 13 cụm, quyết định có cấu trúc và tương thích gói v2 |
| T4 | Có nhánh điều hướng theo policy, xác nhận lại, hỏi chen, giới hạn hỏi, thu hồi và công cụ hết hạn phiên khi rollback |
| T5 | Đã test API thật với PostgreSQL và mô hình thật, nguồn nghiệp vụ HTTP mô phỏng. Widget Web đạt 26 test. Chưa chạy trình duyệt qua Gateway và các dịch vụ thật |
| T6 | Đã có bằng chứng và cập nhật tài liệu. Chưa phát hành ứng viên vì lỗi gợi ý khoa tăng từ 10 lên 11 |

[Kết quả ứng viên và kiểm chứng](results/specialty-v3/) là nguồn số đo hiện tại. Bộ AI khi review trước PR đạt 713 passed, 3 skipped. Hai ca cần stack đầy đủ, một ca benchmark tùy chọn. Một ca bổ sung xác minh M3 và SVM 2 thật đi tới HANDOFF. p95 messages là 219,78 ms trên cấu hình mô phỏng nguồn nghiệp vụ đã ghi rõ.

Hợp đồng nội bộ đã triển khai gọn gồm SpecialtyDecision với status và candidate_code. Nguồn triệu chứng, mã route và policy/model version được giữ trong NavigationContext, không đưa vào Reply công khai. Mẫu symptom ngoài policy không được suy luận tự do.

Chưa thực hiện tự động commit, push, kích hoạt mô hình hoặc ghi database online trong lần triển khai này. Các bước còn chờ gồm rà nội dung triệu chứng, tập độc lập, giảm lỗi gợi ý khoa và nghiệm thu Web trên stack nghiệp vụ thật.

## 12. Cập nhật cải tiến SVM 2 v3-r3 ngày 01/01/2027

Đã triển khai bản cải tiến `quan-v3-20270101-r3` (giữ nguyên dữ liệu gốc `samples.csv`, kết quả v2/v3 cũ, SVM 1, encoder/FAQ và microservice):

- Tiền xử lý an toàn cả có dấu/không dấu (kể cả cụm `"tôi bị / mình bị / em bị"`, giữ `"bé bị / con bị"`), bỏ khôi phục 1-gram mơ hồ trong `app/nlu/specialty_model.py`, giữ cụm 2–3 từ.
- Chính sách điều hướng nháp phát triển `data/specialties/v3/navigation-policy.json` (18 route đủ 9 khoa, cả trực tiếp và hỏi làm rõ 2 lượt); nâng cấp `route(text)` và `PolicyItem.resolve_choice(text)` / `match_choice(text)` hỗ trợ có dấu/không dấu/số thứ tự, giữ `eye_ambiguity`/`nhi_ambiguity`, và hiển thị sẵn danh sách lựa chọn đánh số `1, 2, 3...` ở câu hỏi làm rõ.
- Mở rộng `NavigationContext` (`symptom_text`, `clarified_answers`), ghép ngữ cảnh 2 lượt khi gọi SVM 2 và giữ ngữ cảnh qua hỏi chen FAQ.
- Tăng cường `safety.py`, `symptom_request()`, và thêm `ReviewedSymptom` (tách khỏi `service_label_verified`, kiểm tra `policy_version`) trong `training/specialty_feedback.py`.
- Kết quả huấn luyện thật với MiniLM: trên 216 câu dịch vụ giảm lỗi từ **11 xuống 3** (`Macro-F1` 9 khoa **83,31%**, 11 nhãn **76,25%**, đúng trên lượt gợi ý **98,17%**); trên 88 câu triệu chứng độc lập nháp (`symptom-eval.csv`) đạt **42 đúng / 1 sai / 29 hỏi lại** ở 72 câu thuộc 9 khoa (đúng trên lượt gợi ý **97,67%**, Macro-F1 **69,03%**). Chi tiết: [results/specialty-v3-r3/](results/specialty-v3-r3/).
- Chưa bật mặc định `AI_SPECIALTY_SYMPTOMS_ENABLED` (giữ `false`) vì `navigation-policy.json` và `symptom-eval.csv` là dữ liệu phát triển của nhóm, cần duyệt lâm sàng trước khi dùng production.


## Gói tương thích r4 — 01/01/2027

Xem [dữ liệu, xuất–nhập gói và rollback](MODEL_PACKAGING.md). r4 khóa tiền xử lý cùng mô hình và bổ sung ZIP chung M3/SVM 2/FAQ. Policy nghiên cứu là DRAFT, chưa kiểm định lâm sàng. AI_INTENT_VERSION chọn release đã đăng ký mà không đổi active chung. Số đo r3 giữ nguyên, r4 không train lại.
