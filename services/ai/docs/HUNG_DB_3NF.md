# Giai đoạn 4 · Thiết kế 3NF cho FAQ và phản hồi

**Phạm vi.** Năm bảng của Hưng trong AI Service. [Migration 002_content](../alembic/versions/002_content.py) và [kiểm thử](../tests/test_content_migration.py) đã có trong repo. Khi thiếu quyền cài `btree_gist`, xem [cách dùng hai kiểu khoảng](../alembic/versions/#phạm-vi-của-002_content). Theo [kiến trúc](HQH_Care_AI_Kien_truc.docx), [phân công](HQH_Care_AI_Phan_cong_cuoi_ky.docx) và [kế hoạch mục 4](HUNG_AI.md#giai-doan-4), thêm `002_content` sau `003_models`. Chín bảng hiện có giữ nguyên. Kết luận 3NF dưới đây chỉ áp dụng cho năm quan hệ mới với các quy tắc nghiệp vụ đã nêu.

## 1. Mỗi dòng biểu diễn điều gì?

```mermaid
erDiagram
    faq_entries ||--o{ faq_versions : "có phiên bản"
    faq_versions ||--o{ faq_variants : "có cách hỏi"
    chat_sessions ||--o{ chat_messages : "chứa"
    chat_messages ||--o{ chat_feedback : "nhận góp ý"
    chat_feedback ||--o{ feedback_reviews : "được duyệt"
```

Hai bảng chat đã có trong [001_chat.py](../alembic/versions/001_chat.py). Tin nhắn ở đây là một lượt có cả yêu cầu và phản hồi. `message_id` trong [Feedback](../app/schemas.py) nhận diện lượt được đánh giá. Một phiên bản phản hồi thuộc đúng một tin, một quyết định duyệt thuộc đúng một phiên bản phản hồi.

### Quy tắc nghiệp vụ dùng để xác định khóa

1. `faq_code` duy nhất toàn kho và ổn định qua các lần sửa. Một chủ đề thuộc một nhóm. Tên nhóm hiển thị do cấu hình quản lý. Khi phân loại lại, đổi nhóm ở chủ đề. Nếu phải giữ nhóm lịch sử, chuyển nhóm sang phiên bản và bỏ cột ở chủ đề.
2. Số phiên bản tăng theo chủ đề, kể cả khi đổi cơ sở. Mỗi phiên bản có đúng một cơ sở, một câu hỏi chuẩn, một câu trả lời và một tham chiếu nguồn chính. Cùng chủ đề có thể có các phiên bản áp dụng cho các cơ sở khác nhau. Dữ liệu thử hiện chỉ có một cơ sở. Nếu nhóm quy định **mỗi chủ đề vĩnh viễn thuộc đúng một cơ sở**, chuyển `facility_code` sang `faq_entries` và chỉ cần chống chồng thời gian theo `faq_id`.
3. Mỗi cách hỏi nằm trên một dòng, duy nhất theo văn bản đã lưu trong một phiên bản. Câu không dấu có thể là biến thể độc lập. Không coi hai câu giống nhau sau khi bỏ dấu là cùng khóa. Không dùng câu đánh giá hoặc hiệu chỉnh làm biến thể.
4. Một tin có nhiều lần phản hồi. Mỗi lần là một ảnh chụp trọn vẹn của đánh giá và hai quyền tại thời điểm gửi. Mỗi lần duyệt có thứ tự riêng trong một phản hồi. Mốc thời gian và người duyệt có thể trùng nhau, nên không dùng làm khóa.
5. Các mã cơ sở và người duyệt tham chiếu định danh nghiệp vụ do hệ thống tương ứng quản lý. AI không sao chép hồ sơ tài khoản, thông tin cơ sở hoặc tạo khóa ngoại xuyên dịch vụ.

## 2. Từ điển dữ liệu

Mọi cột đều `NOT NULL` trừ cột đánh dấu `?`. Các khóa chính dùng `uuid`. Số thứ tự dùng `integer` dương. Dùng `timestamptz` cho thời điểm, định dạng theo giờ Việt Nam ở biên ứng dụng. Mã và nội dung bắt buộc có ít nhất một ký tự ngoài khoảng trắng. Đề xuất dùng khóa thay thế để liên kết và ràng buộc `UNIQUE` để bảo vệ khóa nghiệp vụ.

### faq_entries — một chủ đề

| Cột | Kiểu | Quy tắc |
| --- | --- | --- |
| `faq_id` | uuid | PK |
| `faq_code` | text | UNIQUE, ví dụ `HNG-F11` |
| `group_code` | text | Mã nhóm, ví dụ `location` |
| `created_at` | timestamptz | Thời điểm tạo chủ đề |

Không lặp tên nhóm, câu trả lời, ID phiên bản đang dùng hay cờ đang hiệu lực. Chọn phiên bản theo cơ sở và thời điểm tra. Không suy ý định từ bốn nhóm của Hưng cho cả 48 mục khi nhóm chưa chốt ánh xạ.

### faq_versions — một lần biên soạn của chủ đề

| Cột | Kiểu | Quy tắc |
| --- | --- | --- |
| `version_id` | uuid | PK |
| `faq_id` | uuid | FK tới `faq_entries.faq_id`, RESTRICT khi xóa |
| `version_no` | integer | UNIQUE cùng `faq_id`, lớn hơn 0 |
| `facility_code` | text | Mã ổn định, không dùng tên hiển thị làm mã |
| `question`, `answer` | text | Hai cột riêng, giữ nguyên dấu |
| `source_ref` | text | Một định danh nguồn có loại, xem quy ước bên dưới |
| `draft_source` | text | Nguồn biên soạn của phiên bản, ví dụ `ai_draft_hung` |
| `status` | text | Đề xuất `DRAFT`, `APPROVED`, `REVOKED` |
| `approved_by`?, `approved_at`? | uuid, timestamptz | Cặp thông tin duyệt |
| `valid_from`, `valid_to`? | timestamptz | Đầu tính vào khoảng, cuối không tính. Không có cuối nghĩa là chưa ấn định hạn |
| `created_at` | timestamptz | Thời điểm tạo phiên bản |

- Luồng đề xuất `DRAFT → APPROVED → REVOKED`. Bản nháp chưa có người và thời điểm duyệt. Bản đã duyệt hoặc đã thu hồi có đủ cả hai. Thu hồi giữ nguyên thông tin duyệt cũ. Muốn phục hồi nội dung, tạo phiên bản mới. Không tự duyệt dữ liệu chỉ vì có ngày hiệu lực.
- Chuyển [CSV nháp](../data/drafts/hung/faq.csv) sang DB bằng bước nhập riêng. Ví dụ lưu một định danh nguồn như `simulated:MP-05` hoặc `project:BRD#RL-08`. Phần mềm tra tài liệu gốc theo danh mục nguồn đã chốt, bảo toàn tham chiếu gốc khi nhập và xuất. Nếu chưa có danh mục, dùng cả đường dẫn gốc sau tiền tố. Không lưu thêm `source_type` suy ra được từ định danh này. Chỉ dùng `draft_source` để ghi xuất xứ biên soạn. Hai phiên bản cùng căn cứ vẫn có thể do hai người soạn.
- `model_versions.faq_version` trong [003_models.py](../alembic/versions/003_models.py) xác định cả bộ FAQ. Tệp mô tả chỉ mục liệt kê các `version_id` của bộ đó. Một phiên bản nội dung có thể xuất hiện trong nhiều bộ.

### faq_variants — một cách hỏi tương đương

| Cột | Kiểu | Quy tắc |
| --- | --- | --- |
| `variant_id` | uuid | PK |
| `version_id` | uuid | FK tới `faq_versions.version_id`, RESTRICT khi xóa |
| `variant_text` | text | UNIQUE cùng `version_id`, so sánh theo văn bản đã lưu |
| `created_at` | timestamptz | Thời điểm thêm |

Chuẩn hóa Unicode NFC và khoảng trắng trước khi ghi, giữ dấu. So với câu chuẩn và bộ truy vấn dành riêng ở bước nhập. Chỉ sửa nội dung và biến thể của bản nháp. Khi đã duyệt, muốn đổi nội dung hoặc thêm biến thể thì tạo phiên bản mới. Bản đã duyệt vẫn cho phép đóng khoảng hiệu lực hoặc thu hồi theo quy tắc mục 4.

### chat_feedback — một lần đánh giá tin nhắn

| Cột | Kiểu | Quy tắc |
| --- | --- | --- |
| `feedback_id` | uuid | PK của lần gửi |
| `message_id` | uuid | FK tới `chat_messages.message_id`, ON DELETE CASCADE |
| `revision` | integer | UNIQUE cùng `message_id`, lớn hơn 0 |
| `rating` | text | `HELPFUL` hoặc `NOT_HELPFUL` |
| `correction`? | text | Nếu có, chứa ký tự ngoài khoảng trắng và dài tối đa 500 ký tự |
| `consent_to_review`, `consent_to_train` | boolean | Quyền rà soát bắt buộc khai, quyền học mặc định false |
| `created_at` | timestamptz | Thời điểm gửi |

Áp dụng `CHECK (consent_to_review OR (correction IS NULL AND NOT consent_to_train))` khớp [schema API](../app/schemas.py). Có quyền xem xét vẫn có thể từ chối cho học. Không lưu `owner_id`, `session_id`, bản sao tin nhắn, nhãn dự đoán hoặc quyết định duyệt mới nhất.

### feedback_reviews — một quyết định duyệt trên một lần đánh giá

| Cột | Kiểu | Quy tắc |
| --- | --- | --- |
| `review_id` | uuid | PK |
| `feedback_id` | uuid | FK tới `chat_feedback.feedback_id`, ON DELETE CASCADE |
| `review_no` | integer | UNIQUE cùng `feedback_id`, lớn hơn 0 |
| `reviewer_id` | uuid | Người đưa ra quyết định |
| `decision` | text | Đề xuất `APPROVED` hoặc `REJECTED` |
| `reason` | text | Ghi lý do, tránh thông tin định danh |
| `corrected_intent`? | text | Nhãn sửa nếu có, thuộc 8 nhãn của [Intent](../app/schemas.py) |
| `reviewed_at` | timestamptz | Thời điểm duyệt |

`review_no` giúp xếp thứ tự khi hai quyết định có cùng thời điểm. Không có dòng duyệt nghĩa là chưa có quyết định. Trạng thái trả về của API và quyền xuất mẫu là hai việc riêng. Chỉ xuất bản đã khử định danh, đủ quyền, đã duyệt và không trùng họ kiểm thử.

## 3. Kiểm tra dạng chuẩn

Một phụ thuộc hàm `X → A` có nghĩa là hai dòng trùng các giá trị trong X phải trùng A **trên mọi trạng thái dữ liệu hợp lệ**. Khóa ứng viên là siêu khóa tối thiểu. Với mỗi phụ thuộc không tầm thường trong bao đóng, 3NF yêu cầu X là siêu khóa hoặc A thuộc ít nhất một khóa ứng viên. BCNF đòi hỏi X là siêu khóa. Xem [Rensselaer Polytechnic Institute, bài 6 về chuẩn hóa](https://cs.rpi.edu/~sibel/csci4380/fall2026/lecture_notes/lecture6.html) và [García-Molina, Ullman và Widom, Database Systems: The Complete Book](https://www2.cs.uh.edu/~dss/teaching/COSC6340/public/textbooks/GarciaMolinaUllmanWidom-DBsys.pdf#page=139).

### Tập phụ thuộc dùng để kiểm tra

Trong mỗi dòng, từng khóa ở hai cột giữa xác định **toàn bộ các cột** của quan hệ đó. Cột cuối là những thuộc tính không nằm trong bất kỳ khóa ứng viên nào. Đây là giả thiết nghiệp vụ để kiểm chứng, không suy ra từ việc dữ liệu mẫu tình cờ không trùng.

| Quan hệ | Khóa chính | Khóa ứng viên khác | Thuộc tính ngoài khóa |
| --- | --- | --- | --- |
| faq_entries | faq_id | faq_code | group_code, created_at |
| faq_versions | version_id | faq_id, version_no | facility_code, question, answer, source_ref, draft_source, status, approved_by, approved_at, valid_from, valid_to, created_at |
| faq_variants | variant_id | version_id, variant_text | created_at |
| chat_feedback | feedback_id | message_id, revision | rating, correction, consent_to_review, consent_to_train, created_at |
| feedback_reviews | review_id | feedback_id, review_no | reviewer_id, decision, reason, corrected_intent, reviewed_at |

**Ví dụ tính bao đóng.** Với `chat_feedback`, một tin có thể có nhiều lần sửa, nên `message_id` riêng lẻ không quyết định đánh giá. Nhiều tin có cùng số lần sửa, nên `revision` riêng lẻ cũng không quyết định đánh giá. Cặp `(message_id, revision)` xác định `feedback_id`, từ đó xác định trọn dòng. Bỏ bất kỳ thành phần nào thì mất tính duy nhất. Đây là khóa ứng viên thứ hai.

**Kiểm tra lần lượt.**

- **1NF.** Mỗi ô chứa một giá trị theo miền đã định. Tách từng cách hỏi, từng lần gửi và từng quyết định thành dòng riêng. Không lưu mảng câu hỏi hoặc chuỗi lịch sử ghép bằng dấu phân cách.
- **2NF.** Không có thuộc tính ngoài khóa nào phụ thuộc vào một phần thực sự của khóa ghép. Ví dụ `version_id` trong bảng biến thể không tự xác định thời điểm thêm từng cách hỏi. Tương tự, `feedback_id` không tự xác định người duyệt của từng quyết định.
- **3NF.** Theo tập phụ thuộc trên, nếu X không chứa khóa nào, không áp dụng được phụ thuộc nào để mở rộng X. Khi đó `X⁺ = X`. Nếu X chứa một khóa thì `X⁺` là toàn bộ quan hệ. Do đó mọi phụ thuộc không tầm thường đều có vế trái là siêu khóa. Cả năm quan hệ đạt 3NF và cả BCNF **với tập phụ thuộc đã nêu**.

Phân tích trên xét khóa không rỗng, các cột khóa bắt buộc có giá trị. Các trường tùy chọn biểu diễn thông tin còn thiếu, không dùng `NULL` làm định danh. Ràng buộc có điều kiện như “được học thì được xem xét” không tạo phụ thuộc hàm toàn cục giữa hai cờ. Chẳng hạn cùng giá trị `consent_to_train = false` vẫn có thể có hai giá trị khác nhau cho `consent_to_review`.

### Những thay đổi có thể phá 3NF

| Nếu thêm cột | Phụ thuộc phát sinh | Cách tránh |
| --- | --- | --- |
| `owner_id` trong `chat_feedback` | `message_id → owner_id` qua phiên. Một tin có nhiều phản hồi. | Truy vấn chủ sở hữu qua `chat_messages → chat_sessions`. |
| `faq_id` trong `faq_variants` | `version_id → faq_id`. Một phiên bản có nhiều biến thể. | Nối qua `faq_versions`. |
| `message_id` trong `feedback_reviews` | `feedback_id → message_id`. Một phản hồi có nhiều lần duyệt. | Nối qua `chat_feedback`. |
| `group_name` trong `faq_entries` hoặc `facility_name` trong `faq_versions` | Mã nhóm hoặc cơ sở quyết định tên, trong khi mã ấy không duy nhất trong bảng. | Tra tên từ danh mục có thẩm quyền. |
| `source_type` cùng định danh nguồn có loại | `source_ref → source_type`. Nhiều mục có thể cùng căn cứ. | Đọc loại từ định danh nguồn hoặc tách danh mục nguồn khi mở rộng. |

Khóa UUID chỉ hỗ trợ định danh. Nó không loại bỏ các phụ thuộc vừa nêu. Khi cần nhiều nguồn cho một phiên bản hoặc nhiều cơ sở cho cùng một lần phát hành, cần rà lại mô hình và thống nhất quan hệ bổ sung với nhóm trước khi thay đổi phạm vi năm bảng.

### Đối chiếu bằng bao đóng

Đã đối chiếu 16.928 tập thuộc tính trên năm quan hệ. Kiểm tra riêng từng quan hệ, không gộp cột của các bảng khác nhau. Với mỗi bảng, dùng hai phụ thuộc cơ sở là khóa chính xác định các cột còn lại và khóa ứng viên thứ hai xác định khóa chính. Cả năm bảng đều có đúng hai khóa tối thiểu theo mô hình này. Khi thêm lần lượt năm phụ thuộc dư ở bảng trên, mỗi trường hợp đều xuất hiện vi phạm 3NF.

Kiểm tra này xác nhận phép suy luận từ các phụ thuộc đã khai báo. Nó không thể phát hiện một quy tắc nghiệp vụ chưa được đưa vào mô hình. Ví dụ, nếu `faq_id` cố định cơ sở, cần thêm `faq_id → facility_code` khi kiểm tra `faq_versions`. Khi đó chính phụ thuộc này sẽ vi phạm 3NF.

Có thể lặp lại phép kiểm tra trên bảng khóa ở mục 3 bằng Git Bash từ `services/ai`. Đoạn mã chỉ đọc tài liệu và dùng thư viện chuẩn Python.

```bash
./.venv/Scripts/python.exe - <<'PY'
from itertools import combinations
from pathlib import Path

def check(columns, dependencies):
    keys, expanded = [], []
    for size in range(len(columns) + 1):
        for values in combinations(sorted(columns), size):
            x = set(values)
            closure = x.copy()
            while True:
                before = len(closure)
                for left, right in dependencies:
                    if left <= closure:
                        closure.update(right)
                if len(closure) == before:
                    break
            if closure == columns:
                if not any(key <= x for key in keys):
                    keys.append(x)
            elif closure != x:
                expanded.append((x, closure - x))
    prime = set().union(*keys)
    violations = [(x, y - prime) for x, y in expanded if y - prime]
    return keys, violations, expanded

controls = {
    "faq_entries": ("group_code", "group_name"),
    "faq_versions": ("source_ref", "source_type"),
    "faq_variants": ("version_id", "faq_id"),
    "chat_feedback": ("message_id", "owner_id"),
    "feedback_reviews": ("feedback_id", "message_id"),
}
lines = Path("docs/HUNG_DB_3NF.md").read_text(encoding="utf-8").splitlines()
for table, (left, extra) in controls.items():
    row = next(line for line in lines if line.startswith("| " + table + " |"))
    pk, alt, rest = (set(cell.strip().split(", ")) for cell in row.split("|")[2:5])
    cols = pk | alt | rest
    deps = [(pk, cols - pk), (alt, pk)]
    keys, violations, expanded = check(cols, deps)
    assert len(keys) == 2 and pk in keys and alt in keys
    assert not violations and not expanded
    control = ({left}, {extra})
    assert control in check(cols | {extra}, deps + [control])[1]
    print(table, 2 ** len(cols), "OK")
PY
```

## 4. Các ràng buộc PostgreSQL cần triển khai

### Không cho hai bản đã duyệt chồng thời gian

3NF không ngăn được hai phiên bản hợp lệ cùng lúc. Dùng khoảng `[valid_from, valid_to)` và kiểm tra riêng khoảng rỗng. Đoạn SQL sau minh họa phần ràng buộc trong `CREATE TABLE faq_versions`.

```sql
CONSTRAINT ck_faq_period CHECK (valid_to IS NULL OR valid_from < valid_to),
CONSTRAINT ck_faq_approval CHECK (
    (status = 'DRAFT' AND approved_by IS NULL AND approved_at IS NULL)
    OR
    (status IN ('APPROVED', 'REVOKED')
     AND approved_by IS NOT NULL AND approved_at IS NOT NULL)
),
CONSTRAINT ex_faq_approved_period EXCLUDE USING gist (
    faq_id WITH =,
    facility_code WITH =,
    tstzrange(valid_from, valid_to, '[)') WITH &&
) WHERE (status = 'APPROVED')
```

`status`, `faq_id`, `facility_code` và `valid_from` bắt buộc có giá trị. Khoảng kết thúc lúc 09:00 và khoảng bắt đầu đúng 09:00 không giao nhau. Điều kiện trong `WHERE` cho phép soạn bản nháp song song. Tham khảo [kiểu khoảng và chống giao nhau](https://www.postgresql.org/docs/18/rangetypes.html#RANGETYPES-CONSTRAINT), [điều kiện lọc của EXCLUDE](https://www.postgresql.org/docs/18/sql-createtable.html) và [btree_gist cho uuid và text](https://www.postgresql.org/docs/18/btree-gist.html).

### Giao dịch và truy vấn

1. **Duyệt FAQ.** Khóa dòng chủ đề bằng `SELECT ... FOR UPDATE`. Đọc lại lịch của cơ sở trong giao dịch. Chỉ đóng bản đang mở có ngày bắt đầu sớm hơn. Đóng nó trước khi duyệt bản kế tiếp, không sửa các khoảng đã kết thúc. Nếu lịch đã xếp bị xung đột, hủy giao dịch. Khi nhập hàng loạt, khóa các chủ đề theo cùng thứ tự, hoàn tác cả đợt nếu bất kỳ mục nào xung đột. [PostgreSQL mô tả khóa dòng](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS).
2. **Tra FAQ.** Lọc đúng cơ sở, `APPROVED`, `valid_from <= t` và `(valid_to IS NULL OR t < valid_to)`. Khi thu hồi bản tương lai, giữ hạn đã đặt cho bản cũ. Khi không còn bản hợp lệ, trả `NO_MATCH`. Nếu có bản hợp lệ nhưng không thể phục vụ do thiếu chỉ mục hoặc lỗi nguồn, báo `DATA_UNAVAILABLE` và cho tra lại. Không tự gia hạn.
3. **Gửi và duyệt góp ý.** Kiểm tra chủ phiên qua tin nhắn. Khóa dòng tin trước khi cấp số `revision`. Luồng duyệt cũng khóa tin trước, rồi khóa phản hồi, đọc lại quyền và tính `review_no`. Không dùng `MAX + 1` ngoài giao dịch có khóa. API chưa có mã chống gửi trùng cho góp ý. Cần chốt cách nhận diện lần gửi lại trước khi coi hai yêu cầu giống nhau là một.
4. **Xuất mẫu.** Chọn phiên bản mới nhất của mỗi tin trước, sau đó chọn quyết định mới nhất của chính phiên bản ấy. Cuối cùng mới lọc quyền, quyết định duyệt, khử định danh và loại trùng. Nếu lọc quyền trước khi chọn bản mới nhất, hệ thống có thể dùng lại bản đã bị rút quyền.
5. **Xóa.** Khi xóa phiên, khóa ngoại trong `001_chat` xóa các tin. Hai khóa ngoại mới xóa tiếp phản hồi và lịch sử duyệt. Hết hạn phiên không đồng nghĩa xóa dòng. Việc thu hồi quyền hoặc xóa tin không tự thu hồi tệp đã xuất.

**Chỉ mục.** PostgreSQL tạo chỉ mục cho khóa chính và `UNIQUE`. Các khóa ghép đều bắt đầu bằng cột khóa ngoại nên chưa cần thêm chỉ mục đơn trùng tiền tố. Kiểm tra kế hoạch truy vấn trước khi bổ sung. Xem [ràng buộc và chỉ mục PostgreSQL](https://www.postgresql.org/docs/18/ddl-constraints.html) và [chỉ mục nhiều cột](https://www.postgresql.org/docs/18/indexes-multicolumn.html).

## 5. Kế hoạch kiểm chứng trên Neon test

[Neon liệt kê btree_gist](https://neon.com/docs/extensions/pg-extensions) trong các tiện ích được hỗ trợ. Điều này chưa chứng minh tiện ích đã được cài hoặc tài khoản của nhóm có đủ quyền. Dùng riêng `AI_TEST_DATABASE_URL` trực tiếp qua TLS và schema cô lập theo [conftest.py](../tests/conftest.py). [Neon khuyến nghị kết nối trực tiếp cho migration](https://neon.com/docs/connect/connection-pooling). Không tự chuyển sang URL của ứng dụng.

Trước khi tạo bảng, kiểm tra phiên bản PostgreSQL, `pg_available_extensions`, `pg_extension`, schema cài tiện ích, quyền sử dụng và `SHOW search_path`. Thử tạo ràng buộc với đúng đường dẫn tìm kiếm của schema thử. Không thêm schema cho phép bên không tin cậy tạo đối tượng vào đường dẫn này. [Hướng dẫn của PostgreSQL về search_path](https://www.postgresql.org/docs/18/ddl-schemas.html#DDL-SCHEMAS-PATH).

| Ca | Thao tác trong schema thử | Kết quả cần đạt |
| --- | --- | --- |
| Khóa nghiệp vụ | Dùng UUID mới nhưng trùng mã FAQ, cặp chủ đề và phiên bản, cách hỏi trong bản, số lần góp ý hoặc số lần duyệt | Từ chối từng trường hợp. Cho phép cùng câu biến thể ở hai phiên bản khác nhau. |
| Toàn vẹn | Dùng khóa ngoại không tồn tại, số thứ tự 0, khoảng rỗng, thời điểm kết thúc trước lúc bắt đầu hoặc bản đã duyệt thiếu người duyệt | Ghi thất bại, không có dữ liệu dở dang. |
| Hiệu lực | Hai giao dịch duyệt cùng FAQ và cơ sở với thời gian chồng nhau. Thử thêm khoảng liền kề, cơ sở khác và bản chưa có hạn cuối | Không bao giờ tồn tại hai bản đã duyệt cùng hiệu lực ở một cơ sở. Mốc chung chỉ lấy bản mới. |
| Thu hồi | Thu hồi bản sắp áp dụng, sau đó tra ngay trước và ngay tại mốc cũ kết thúc | Giữ mốc cũ. Báo khoảng trống, không tự phục hồi nội dung. |
| Nhập | Nhập cùng nội dung hai lần rồi thử đợt có mục 48 xung đột | Không nhân bản, không ghi đè trạng thái hiện hành. Đợt lỗi hoàn tác toàn bộ. |
| Phản hồi | Gửi nội dung sửa khi thiếu quyền rà soát, bật riêng quyền học, thử 500 và 501 ký tự | Từ chối quyền không hợp lệ. Với quyền hợp lệ và nội dung có nghĩa, nhận 500 và từ chối 501. |
| Lịch sử | Duyệt lần 1 rồi rút quyền ở lần 2. Thử hai quyết định cùng thời điểm và hai lượt ghi đồng thời | Không xuất bản cũ, không trùng số thứ tự. Quyết định mới nhất theo số duyệt. |
| Xóa | Hai tin có lịch sử. Xóa một tin, thử hết hạn rồi xóa phiên | Chỉ xóa chuỗi thuộc tin được xóa. Hết hạn giữ nguyên dữ liệu. Xóa phiên dọn các chuỗi còn lại. |
| Migration | Nâng `003_models → 002_content`, hạ về `003_models`, nâng lại trong schema thử có dữ liệu cũ | Đếm 9 → 14 → 9 → 14 bảng nghiệp vụ, bỏ qua `alembic_version`. Bảo toàn dữ liệu cũ và tiện ích dùng chung. |

**Giới hạn.** Kết luận chuẩn hóa là kết luận về thiết kế. Cần xác minh các giả thiết nghiệp vụ khi ghép nhóm, đặc biệt phạm vi cơ sở, cách ánh xạ nguồn và quy ước duyệt. Chưa thực thi migration hoặc kiểm thử tích hợp trong bước này.
