> Kết quả phát triển r3 được lưu nguyên số liệu. Metadata clinical_samples và trạng thái policy đã sửa ở r4. Bộ 88 câu đã xem khi phát triển, chưa phải kiểm định ngoài thực tế độc lập. Xem [r4](../specialty-v4/README.md).

# Kết quả ứng viên SVM 2 v3-r3 (`quan-v3-20270101-r3`) ngày 01/01/2027

Ứng viên `quan-v3-20270101-r3` giữ nguyên **11 nhãn** (9 mã khoa Catalog + `ASK_MORE` + `OUT_OF_SCOPE`) và **encoder MiniLM 384 chiều dùng chung** (`e8f8c211226b894fcb81acc59f3b34ba3efd5f42`), không thay đổi SVM 1 của Huy, FAQ/encoder của Hưng hay các microservice khác.

## Cải tiến chính so với `quan-v3-20270101`

1. **Tiền xử lý dùng chung train/runtime (`app/nlu/specialty_model.py`)**:
   - Bóc tiền tố đặt lịch/câu hỏi và cụm mở đầu triệu chứng ngôi thứ nhất người lớn (`tôi bị / mình bị / em bị`, cả có dấu lẫn không dấu) mà **không** cắt nhầm danh từ y khoa (`tim`, `nội`, `mắt`, `nhi`, `tim cho bé`), tín hiệu nhi khoa (`bé bị / con bị`) hay phủ định (`không muốn khám mắt`, `tôi không bị đau mắt`).
   - **Loại bỏ khôi phục 1-gram mơ hồ** (`AMBIGUOUS_UNIGRAMS`: `mat`, `mau`, `ho`, `tai`, `da`, `co`, `dang`, `ky`, `that`, `xa`, `trong`, `thanh`, `sua`, `tim`, `nhi`, `noi`, `do`, `mo`, `dau`) cả lúc học lẫn lúc suy luận, vẫn giữ khôi phục cụm 2–3 từ và không sửa `app/nlu/accents.py` của SVM 1.
2. **Dữ liệu triệu chứng và ngữ cảnh làm rõ từ Navigation Policy (`data/specialties/v3/navigation-policy.json`)**:
   - 18 route nháp phát triển bao phủ đủ **9/9 khoa** ở cả nhánh trực tiếp lẫn nhánh hỏi làm rõ 2 lượt (170 mẫu `NAV-*` chỉ vào `train`, gồm mô tả lượt 1, câu trả lời lựa chọn và tổ hợp `triệu chứng lượt 1. câu trả lời lượt 2`).
   - Hiển thị sẵn danh sách lựa chọn đánh số `1, 2, 3...` ngay dưới câu hỏi làm rõ (`format_question`) và ánh xạ số thứ tự về nội dung lựa chọn của policy nháp trước khi gọi SVM 2 (`resolve_choice`).
3. **Tối ưu siêu tham số trên CV 5-fold theo family + validation (`training/train_specialty_v3.py`)**:
   - Thử `C ∈ {0.25, 0.5, 1, 2, 4, 8}`, `class_weight ∈ {None, "balanced"}` và lưới 63 cặp `(minimum, margin)` với tiêu chí phạt nặng gợi ý sai (`correct - 3 * wrong_suggestions`).
   - Cấu hình khóa trước khi chấm test: **`C = 2.0`, `class_weight = None`, `minimum = 0.0`, `margin = 0.75`**.

## So sánh trên cùng 216 câu dịch vụ (11 nhãn: 232 câu)

| Chỉ số trên 216 câu dịch vụ | S3 v2 | `quan-v3-20270101` | **`quan-v3-20270101-r3`** |
| --- | ---: | ---: | ---: |
| Đúng | 130 | 165 | 161 |
| **Gợi ý sai** | 10 | 11 | **3** |
| Số nhóm bị gợi ý sai / 54 | — | 7 | **2** |
| Hỏi lại (`?`) | 76 | 40 | 52 |
| Đúng / lượt có gợi ý | — | 93,75% | **98,17%** (161/164) |
| **Macro-F1 (9 khoa)** | 72,09% | 82,63% | **83,31%** |
| **Macro-F1 (11 nhãn / 232 câu)** | — | 74,95% | **76,25%** |

Trên 16 câu bổ sung của bộ 232 câu: 8/8 `ASK_MORE` đúng, 4/8 `OUT_OF_SCOPE` đúng (4 câu còn lại về `ASK_MORE`), **0 gợi ý sai mã khoa**.

## Đánh giá trên bộ triệu chứng phát triển bổ sung (`symptom-eval.csv`, 88 câu)

Bộ 88 câu (8 câu × 9 khoa + 8 `ASK_MORE` + 8 `OUT_OF_SCOPE`) không trùng `fold(text)` với `samples.csv` lẫn `navigation-policy.json`. Bộ này đã được xem trong quá trình phát triển nên không được coi là tập kiểm định độc lập. Kiểm tra trùng câu và family không thay thế rà soát ngữ nghĩa.

| Chỉ số | Kết quả |
| --- | ---: |
| Tổng 88 câu: đúng / gợi ý sai / hỏi lại | 49 / 2 / 44 |
| 72 câu triệu chứng thuộc 9 khoa: đúng / sai / hỏi lại | **42** / **1** / 29 |
| Đúng trên lượt có gợi ý (72 câu) | **97,67%** (42/43) |
| **Macro-F1 (9 khoa trên 72 câu)** | **69,03%** |
| Macro-F1 (11 nhãn trên 88 câu) | 58,60% |

## Lưu ý nguồn gốc & trạng thái phát hành

- `data/specialties/v3/navigation-policy.json` (`navigation-v3-dev-20270101`, `facility_code: "HQH-DEV"`) và `data/specialties/v3/symptom-eval.csv` là dữ liệu **nháp phát triển do nhóm tự soạn**, chưa có xác nhận lâm sàng.
- `AI_SPECIALTY_SYMPTOMS_ENABLED` vẫn giữ mặc định `false`. Không sửa `samples.csv` hay `docs/results/specialty-v3/`.
- Trọng số nằm trong `artifacts/candidates/specialty/quan-v3-20270101-r3/` (ngoài Git). Các tệp kèm theo: [development.json](development.json), [evaluation.json](evaluation.json), [symptom-evaluation.json](symptom-evaluation.json), [manifest.json](manifest.json).
