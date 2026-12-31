# So sánh truy xuất FAQ trên bản nháp

## V3 · Từ vựng tiếng Việt và khoảng cách điểm

**Kết quả phát triển trên 60 câu hiệu chỉnh.** Giữ nguyên mã băm của 48 FAQ và tập hiệu chỉnh so với V2. Các lựa chọn từ vựng và quy tắc quyết định đã dựa trên phân tích lỗi của bộ này. Kết quả không ước lượng được độ chính xác trên người dùng mới. Chưa mở 96 câu kiểm thử, phê duyệt nội dung hay bật Web.

| Hybrid | Đúng / 48 | Sai / 48 | Hỏi lại / 48 | Thiếu căn cứ / 48 | Top 3 / 48 | Hỏi đúng tập chủ đề / 6 câu mơ hồ | Từ chối ngoài phạm vi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V2 | 21 | 0 | 11 | 16 | 42 | 1 | 6/6 |
| V3, cấu hình chọn trên 60 câu | 32 | 0 | 10 | 6 | 44 | 2 | 6/6 |
| V3, tổng hợp 6 lượt giữ lại từng phần | 32 | 0 | 8 | 8 | 44 | 1 | 6/6 |

### Phân tích 27 câu V2 chưa trả lời trực tiếp

Đáp án đúng đứng hạng 1 ở 7 câu, hạng 2 ở 11 câu, hạng 3 ở 3 câu và ngoài ba vị trí đầu ở 6 câu. Riêng V30 và V41 viết không dấu khiến BM25 không khớp từ nào. Bảng dùng phần số của mã HNG-Vxx và cấu hình V3 chọn trên cả 60 câu.

| Chuyển đổi V2 → V3 | Mã câu | Nhận xét |
| --- | --- | --- |
| Thiếu căn cứ → đúng | 03, 07, 11, 27, 30, 33, 34, 38, 40 | Nhận được cách gọi khác và cụm không dấu về mật khẩu. Một số kết quả có khoảng cách điểm đủ lớn dù hai danh sách không cùng hạng nhất. |
| Hỏi lại → đúng | 12, 18, 24, 36 | Phân biệt hỏi chen, hồ sơ người thân, đổi giờ và biên nhận. |
| Thiếu căn cứ → hỏi lại | 16, 22 | Cả hai danh sách gợi ý đều chứa chủ đề đúng. |
| Vẫn hỏi lại | 08, 10, 15, 26, 32, 42, 45 | V26 và V42 thiếu chủ đề đúng. V08 có chủ đề đúng ở vị trí 4, ngoài ba gợi ý hiển thị. |
| Vẫn thiếu căn cứ | 13, 19, 23, 39, 41 | V13 dễ nhầm thẻ cũ với thay đổi giá. V19, V23, V39 đúng hạng đầu nhưng chưa đủ cách biệt. V41 đã đúng hạng đầu nhưng cosine còn dưới ngưỡng. |

**Hai ca giảm chất lượng trong 21 câu từng trả lời đúng.** V04 về số lượng gợi ý chuyển sang thiếu căn cứ. V14 về xác nhận khoa chuyển sang hỏi lại. Tổng cộng giữ được 19 và cải thiện 13 câu.

**Sáu câu mơ hồ.** V50 và V51 hỏi lại đúng hai chủ đề, gồm trường hợp hồ sơ người thân mà V2 từng trả lời thẳng. V52 và V53 vẫn đề xuất sai tập chủ đề. V49 và V54 thiếu căn cứ. Không trả lời thẳng câu mơ hồ nào.

### Cách tái hiện và giới hạn

- Chạy [lệnh hiệu chỉnh trên bản nháp](../app/retrieval/README.md#faq-release) để tạo `artifacts/demo/faq/validation-rank-margin-v3.json`. Không chạy lại bước chuẩn bị nếu đã có `drafts.json` và `validation.json`.
- `vocabulary=vi-v1` chuẩn hóa cụm từ ở truy vấn trước khi chia đoạn và xếp hạng. Tài liệu, nhãn và câu trả lời giữ nguyên. Từ điển chỉ bao phủ một số cụm không dấu. Cấu hình cũ không có trường này giữ nguyên truy vấn.
- `consensus=rank-margin-v1` áp dụng sau kiểm tra ngưỡng. Khi hai danh sách cùng hạng nhất nhưng chênh lệch cosine giữa hai ứng viên RRF dưới 0,01, cần hỏi lại nếu cả hai đủ điểm. Khi hai danh sách bất đồng, chỉ trả lời đơn nếu điểm đầu đạt ít nhất `2/(k+2)`, hơn hạng hai ít nhất `4/((k+1)(k+2))` và cosine cao hơn ít nhất 0,05. Mỗi bước hạng là hiệu đóng góp RRF của hạng nhất và nhì. Dùng tỷ lệ theo điểm tối đa cho điều kiện này từng gây trả lời sai V13 khi k nhỏ.
- Hybrid được chọn với `k=10`, `min_score≈0.088727`, `min_gap≈0.011091`, `min_cosine=0.4`. Dùng giá trị đầy đủ trong JSON. Đúng hạng nhất 38/48, MRR 0,871, p95 truy xuất 79,54 ms trên máy chạy thử. PyTorch và ONNX cho cùng ba vị trí đầu và quyết định trên cả 60 câu ở cấu hình MiniLM và Hybrid đã chọn.

## 30/12/2026 · Ứng viên Hybrid yêu cầu hai phương pháp đồng thuận

**Bản thử V2 chọn Hybrid.** Trên 48 câu có đáp án, Hybrid trả lời đúng 21, sai 0, hỏi lại 11 và không trả lời 16. Trong 6 câu mơ hồ, còn một lần trả lời thẳng không phù hợp. Cả 6 câu ngoài phạm vi đều được từ chối. Mới đo trên dữ liệu hiệu chỉnh. Chưa chấm 96 câu độc lập hay kích hoạt trên Web.

### Thay đổi so với lần đo ở mục 5.8

- Giảm hệ số chuẩn hóa độ dài `b` của BM25 từ 0,75 xuống 0,25 để giảm bất lợi cho các hướng dẫn dài. Giữ `k1 = 1,2`. Chỉ mục cũ giữ tham số đã lưu. Phải tạo lại chỉ mục và hiệu chỉnh lại ngưỡng khi đổi tham số.
- Với `require_agreement=true`, Hybrid chỉ trả lời trực tiếp khi cùng một mã đứng đầu cả BM25 và MiniLM ở đoạn được xét. Khi ấy điểm RRF đạt `2 / (k + 1)`. Nếu hai bên không đồng thuận, vẫn có thể hỏi lại khi nhiều chủ đề đủ điểm. Nếu chỉ còn một chủ đề nhưng thiếu đồng thuận, trả `NO_MATCH`. Cấu hình cũ thiếu cờ này giữ hành vi cũ.
- Đã thử giảm trọng số theo độ dài, thêm cặp từ liền nhau, lọc từ thông dụng, tăng tần suất từ trong câu hỏi và yêu cầu đồng thuận trên cùng 60 câu. Vì đã xem kết quả khi chọn cách tính điểm, phép chia 6 phần chỉ phục vụ phát triển. Cần bộ độc lập để ước lượng chất lượng khi sử dụng thực tế.

### Kết quả giữ lại từng phần

Hai tệp đầu vào trùng mã SHA-256 ở mục 5.7. Dùng cùng cách chia 6 phần và quy tắc tính điểm ở mục 5.8. Cột đúng và sai chỉ tính 48 câu có đáp án. Cột điểm tính cả các trường hợp đã trả lời thẳng câu mơ hồ hoặc ngoài phạm vi.

| Phương pháp | Đúng | Sai | Recall@3 | MRR | Hỏi lại khi mơ hồ | Từ chối đúng ngoài phạm vi | Điểm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 18 | 2 | 83,33% | 0,738 | 5/6 | 6/6 | 22 |
| MiniLM | 13 | 3 | 77,08% | 0,679 | 3/6 | 5/6 | 10 |
| Hybrid | 21 | 0 | 87,50% | 0,740 | 2/6 | 6/6 | 27 |

Cả sáu lượt cùng chọn Hybrid với `k = 60`, `min_score = 0.016`, `min_gap = 0.0005` và `min_cosine = 0.5` khi hiệu chỉnh riêng phương pháp này. p95 khi chạy lại Hybrid trên 60 câu là 64,85 ms trên Windows CPU, một luồng OpenMP, chưa tính thời gian API và cơ sở dữ liệu. PyTorch và ONNX đồng nhất thứ tự ba kết quả đầu và quyết định trên 60 câu cho từng cấu hình MiniLM và Hybrid đã chọn.

**Ca cần người duyệt xem lại.** Với HNG-V51, người hỏi đưa con đi khám có thể cần thêm hồ sơ hoặc chọn hồ sơ có sẵn. Cả hai bộ xếp hạng cùng chọn QD-F2 và bỏ qua QD-F1. HNG-V50 hỏi lại đúng hai quầy. HNG-V53 hỏi lại sai tập chủ đề. HNG-V49, V52 và V54 chưa đủ căn cứ. Giữ nguyên nhãn và tách riêng kết quả trả lời trực tiếp với chất lượng hỏi lại.

Xem [cách chạy thử và tạo gói](../app/retrieval/README.md#faq-release). Báo cáo cục bộ nằm trong `artifacts/demo/faq/validation-agreement-v2.json`. Các số liệu dưới đây thuộc phiên bản trước.

## Giai đoạn 5.7 · Lần đo ban đầu

**Giai đoạn 5.7 · Kết quả thăm dò.** Hybrid tìm thấy đúng FAQ trong ba vị trí đầu ở 43/48 câu có đáp án. Với ngưỡng thử hiện tại, Hybrid trả lời đúng 26 câu và sai 4 câu. Các câu còn lại được hỏi lại hoặc báo thiếu căn cứ. Chưa đủ cơ sở để chọn cấu hình phục vụ.

## Phạm vi và cách tính

- 48 FAQ và 60 truy vấn đều đang chờ duyệt. Có 32 FAQ thiếu thông tin cơ sở và thời hạn. Phép thử so sánh nội dung, chưa xác nhận quyền sử dụng từng FAQ tại một cơ sở cụ thể.
- Recall@3 và MRR chỉ tính trên 48 câu có một đáp án. Recall@3 là tỷ lệ có đáp án ở vị trí 1 đến 3. MRR lấy trung bình nghịch đảo thứ hạng trên toàn danh sách. Không tìm thấy hoặc gặp lỗi thì đóng góp 0. Thứ hạng được ghi trước khi xét ngưỡng trả lời.
- Với 6 câu mơ hồ, đếm riêng số lần hỏi lại và số lần hỏi lại có tập mã ứng viên khớp hoàn toàn với nhãn. Với 6 câu ngoài phạm vi, chỉ `NO_MATCH` được tính là từ chối đúng. Lỗi kỹ thuật được đếm riêng.
- Đo 60 lượt cho từng phương pháp trên Windows, Python 3.13.15, PyTorch CPU, `OMP_NUM_THREADS=1`. Làm nóng mỗi phương pháp một lượt, luân phiên thứ tự chạy theo câu. Hybrid chạy lại cả hai phép tìm kiếm. p95 là thời gian thứ 57 khi sắp tăng. Phạm vi đo từ lúc bắt đầu truy xuất đến lúc gộp xong thứ hạng, chưa gồm khởi tạo chỉ mục, quyết định trả lời, Neon và API.

## Kết quả truy xuất

| Phương pháp | Đúng hạng 1 | Đúng trong top 3 | Recall@3 | MRR | p50 (ms) | p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 30/48 | 38/48 | 79,17% | 0,729 | 0,28 | 0,36 |
| MiniLM | 26/48 | 37/48 | 77,08% | 0,679 | 24,55 | 28,89 |
| Hybrid RRF | 30/48 | 43/48 | 89,58% | 0,769 | 24,71 | 29,70 |

Có 35/60 câu mà các phương pháp cho kết quả đầu khác nhau hoặc một bên không tìm thấy ứng viên. Hai lượt chạy theo thứ tự cố định và luân phiên cho cùng thứ hạng đích, ba ứng viên đầu và quyết định. Bảng ghi thời gian của lượt luân phiên. Cả ba phương pháp đều hoàn thành 60 lượt không có lỗi thực thi.

## Quyết định với ngưỡng thử

Các ngưỡng dưới đây được đặt trước lần đo đầu để thử đường đi của từng quyết định. Chưa tối ưu hay khóa cấu hình. BM25 dùng `k1=1.2`, `b=0.75`. Hybrid dùng `k=60`.

| Phương pháp | Điểm tối thiểu | Chênh lệch tối thiểu | Cosine bổ sung tối thiểu |
| --- | ---: | ---: | ---: |
| BM25 | 3,0 | 0,75 | — |
| MiniLM | 0,5 | 0,05 | — |
| Hybrid RRF | 0,016 | 0,0005 | 0,5 |

| Trên 48 câu có đáp án | Trả lời đúng | Trả lời sai | Hỏi lại | Thiếu căn cứ |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 29 | 12 | 5 | 2 |
| MiniLM | 19 | 4 | 21 | 4 |
| Hybrid RRF | 26 | 4 | 11 | 7 |

| Phương pháp | Hỏi lại khi mơ hồ | Hỏi lại đúng tập chủ đề | Từ chối đúng ngoài phạm vi |
| --- | ---: | ---: | ---: |
| BM25 | 2/6 | 1/6 | 1/6 |
| MiniLM | 2/6 | 0/6 | 5/6 |
| Hybrid RRF | 2/6 | 0/6 | 6/6 |

## Ba ca cần xem lại

1. **HNG-V03 · Giới hạn của trợ lý.** Mã đúng `HD-F03` đứng thứ 2 với BM25, thứ 4 với MiniLM và thứ 1 với Hybrid. Hybrid vẫn trả `NO_MATCH`. Trường hợp này cho thấy cần kiểm tra riêng ngưỡng sau khi xếp hạng đúng.
2. **HNG-V23 · Đối chiếu lần khám trước khi thanh toán.** MiniLM xếp đúng `QD-F7` đầu tiên. BM25 xếp mã này thứ 8. Hybrid đẩy `HNG-F06` về tình huống đóng thiếu phí lên đầu và trả lời sai. Cần xem lại các câu có cùng từ khóa nhưng khác thao tác.
3. **HNG-V52 · Đổi giờ vừa chọn.** Nhãn gợi ý hai khả năng `HD-F13` và `QD-F8`. Hybrid hỏi lại với `QD-F8` và `QD-F9`. Cần rà cách diễn đạt và nhãn với người duyệt trước khi điều chỉnh ngưỡng. Không tự sửa nhãn theo dự đoán.

## Giới hạn và tái lập

Mỗi FAQ mới có một truy vấn hiệu chỉnh có đích. Mỗi ca trong nhóm mơ hồ hoặc ngoài phạm vi làm tỷ lệ thay đổi 16,67 điểm phần trăm. Giữ 96 truy vấn kiểm thử riêng đến khi khóa cấu hình.

[Lệnh chạy tại thư mục dịch vụ AI](../app/retrieval/README.md#giai-đoạn-57--đánh-giá-trên-60-truy-vấn-hiệu-chỉnh). Báo cáo máy đọc nằm ở `artifacts/demo/faq/validation-rotating-1.json`, được Git bỏ qua. Tệp lưu mã câu, hạng đáp án, ba ứng viên đầu, quyết định, thời gian, lỗi và cấu hình mô hình.

| Đầu vào | SHA-256 của tệp đã đo |
| --- | --- |
| `drafts.json` | `b1760c3519d3290771698314517e8cef8b2bac2b9e1178a519a4747892e50079` |
| `validation.json` | `d55b619388480307ac0361fe86a5ad5189ed9e46d81f3b7c741c44aadd658f63` |

## Giai đoạn 5.8 · Chọn cấu hình thử

**Ứng viên để rà tiếp là BM25 với điểm tối thiểu 7 và chênh lệch tối thiểu 4.** Cả sáu lượt hiệu chỉnh đều chọn cặp ngưỡng này. Trên 48 câu có đáp án, số lượt trả lời sai giảm từ 12 xuống 4 so với bước 5.7, đồng thời số lượt trả lời đúng giảm từ 29 xuống 21. Có 17 câu phải hỏi lại và 6 câu bị từ chối. Hybrid vẫn có Recall@3 cao hơn.

### Cách chọn

[Công cụ hiệu chỉnh](../training/calibrate_faq.py) thử 20 cấu hình BM25, 20 MiniLM và 144 Hybrid. Hybrid thử `k` bằng 10, 30 và 60. Khi thay `k`, ngưỡng điểm và khoảng cách được đổi theo tỉ lệ điểm RRF tối đa. Các cấu hình dùng chung thứ hạng đã tính cho cùng phương pháp và cùng `k`. Sau khi chọn ngưỡng, công cụ chạy lại từng phương pháp từ đầu để kiểm tra kết quả và đo thời gian.

Quy tắc chấm thử do người triển khai đề xuất để ưu tiên giảm câu trả lời sai. Cộng 1 điểm cho mỗi đáp án đúng, 1 điểm cho mỗi lần từ chối đúng câu ngoài phạm vi và 2 điểm khi hỏi lại với đúng tập chủ đề. Trừ 2 điểm khi trả lời sai hoặc trả lời thẳng câu mơ hồ hay ngoài phạm vi. Các trường hợp còn lại nhận 0 điểm. Nếu bằng điểm, ưu tiên lần lượt ít câu trả lời sai hơn, nhiều lần hỏi lại đúng tập chủ đề hơn, nhiều câu trả lời đúng hơn, nhiều lần từ chối đúng hơn, MRR và Recall@3 cao hơn. Đây là quy tắc thử nghiệm của bước 5.8, chưa phải tiêu chí nghiệm thu của nhóm.

Chia 60 câu hiệu chỉnh thành 6 phần theo mã câu, mỗi phần có 8 câu có đáp án, 1 câu mơ hồ và 1 câu ngoài phạm vi. Mỗi lượt dùng 50 câu để chọn ngưỡng cho từng phương pháp và chấm 10 câu còn lại. Mỗi câu chỉ đóng góp một lần vào bảng dưới. Chọn phương pháp bằng tổng điểm trên các phần giữ lại. Cả 60 câu đều thuộc tập hiệu chỉnh nên bảng này chưa đánh giá khả năng tổng quát hóa trên dữ liệu độc lập.

| Tổng hợp 6 lượt | Đúng / 48 | Sai / 48 | Hỏi lại khi mơ hồ / 6 | Đúng tập chủ đề / 6 | Từ chối đúng / 6 | Điểm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 21 | 4 | 6 | 1 | 6 | 21 |
| MiniLM | 13 | 3 | 3 | 0 | 5 | 10 |
| Hybrid RRF | 17 | 3 | 2 | 0 | 6 | 11 |

Cột sai trên 48 câu chưa gồm 1 lần MiniLM trả lời câu ngoài phạm vi và 3 lần Hybrid trả lời thẳng câu mơ hồ. Phép tính điểm đã tính cả những lần này. BM25 vừa tránh được hai loại lỗi đó vừa có thời gian tra cứu ngắn nhất.

### Khi dùng cả 60 câu để đặt ngưỡng

Các cấu hình dưới đây dùng toàn bộ 60 câu để chọn ngưỡng rồi chạy lại trên chính những câu đó. Dùng bảng này để tái lập kết quả và phân tích từng câu. Chỉ bảng tổng hợp 6 lượt ở trên dùng để so sánh chọn phương pháp.

| Cấu hình | Điểm tối thiểu | Chênh lệch | Đúng / sai trên 48 | Recall@3 | MRR | p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 7 | 4 | 21 / 4 | 79,17% | 0,729 | 0,42 |
| MiniLM | 0,6 | 0,075 | 12 / 2 | 77,08% | 0,679 | 49,09 |
| Hybrid, k = 10, cosine ≥ 0,4 | 0,166364 | 0,011091 | 25 / 3 | 89,58% | 0,759 | 45,11 |

Hybrid chọn `k = 10` trong 3 lượt, `k = 30` trong 2 lượt và `k = 60` trong 1 lượt. Số đáp án đúng khi chấm lại cả 60 câu cao hơn đáng kể so với sáu lượt giữ riêng từng phần. Chưa có bằng chứng để dùng mức 25/48 làm dự báo cho tập kiểm thử.

PyTorch và ONNX Runtime tạo riêng vector cho 48 tài liệu và 60 truy vấn. Với hai cấu hình MiniLM và Hybrid trong bảng trên, mỗi phương pháp có 0/60 thay đổi ở hạng đầu, thứ tự ba hạng đầu và quyết định kèm chủ đề. Phép so sánh này dùng chung quy tắc chia đoạn, chưa đo lại tài nguyên của từng backend.

### Các lỗi còn lại của BM25

| Mã câu | Ý cần tra | Chủ đề trả về nhầm |
| --- | --- | --- |
| HNG-V18 | Thêm hồ sơ người thân | Chọn hồ sơ khi đặt hộ |
| HNG-V22 | Tìm giờ thay thế sau khi hết chỗ | Xem giờ khả dụng |
| HNG-V34 | Lấy mã lịch đầy đủ | Hủy lịch |
| HNG-V42 | Tìm quầy thu ngân | Tìm khu lấy mẫu |

Trong 6 câu mơ hồ, chỉ HNG-V51 được gợi ý đúng trọn bộ chủ đề. HNG-V50 có đủ hai mã cần thiết nhưng thừa một mã. HNG-V54 thiếu cả hai mã mong đợi. Cần rà cách diễn đạt, nhãn và độ trùng lặp nội dung với người duyệt trước khi khóa. Không tự động đổi nhãn hoặc thêm câu hiệu chỉnh vào kho FAQ.

**Trạng thái bàn giao.** Cấu hình thử nằm trong `artifacts/demo/faq/calibration-1.json` cùng hai mã băm đầu vào ở trên, phiên bản encoder, các lượt chia và kết quả từng câu. Chưa phát hành cấu hình, chưa kích hoạt BM25 dự phòng, chưa chấm 96 câu kiểm thử. Khi có 48 FAQ được duyệt cho cùng cơ sở và thời điểm, cần chạy lại trên bản xuất hợp lệ, rà các lỗi còn lại và khóa phiên bản trước khi đo độc lập.
