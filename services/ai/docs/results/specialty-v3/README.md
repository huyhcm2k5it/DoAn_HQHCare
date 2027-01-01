# Kết quả ứng viên SVM 2 v3 ngày 01/01/2027

Gói `quan-v3-20270101` dùng encoder MiniLM chung theo revision trong manifest, khôi phục dấu học trên train, trừ vector trung bình train, chuẩn hóa L2 và LinearSVC. Mỗi nếp kiểm định chéo học lại phép biến đổi trên riêng phần train. Chọn C và ngưỡng bằng validation, lưu lựa chọn trước khi chấm test. Các bản kiểm tra đã được xem trong quá trình phát triển, nên đây là số đo phát triển.

| Chỉ số trên cùng 216 câu dịch vụ | S3 v2 | Ứng viên v3 |
| --- | ---: | ---: |
| Đúng | 130 | 165 |
| Sai | 10 | 11 |
| Hỏi lại hoặc không đưa khoa | 76 | 40 |
| Macro-F1 | 72,09% | 82,63% |

Cấu hình chọn là C = 8, điểm tối thiểu 0,25, chênh lệch 0,20. Điểm SVM không phải xác suất.

Trên toàn bộ 232 câu gồm 11 nhãn, Macro-F1 là 74,95%, đúng 176 câu. Tám câu cần hỏi thêm đều về `ASK_MORE`. Trong tám câu ngoài phạm vi, ba câu được nhận là `OUT_OF_SCOPE`, năm câu về `ASK_MORE`. Không gợi ý mã khoa cho 16 câu bổ sung trong phần test này. Đây là bộ nhỏ, chưa đủ kết luận về câu ngoài phạm vi nói chung.

Kiểm tra thêm khi review phát hiện mô hình thô có thể gán “khám da liễu” sang TMH dù khoa này ngoài bộ 9 khoa. Runtime đã bổ sung chặn các cách gọi ngoài Catalog đã biết trước bước suy luận, có test chống hồi quy. Số đo trong JSON là đầu ra mô hình, không cộng lợi ích của chặn runtime vào kết quả train.

**Chưa đề nghị thay gói v2 đang chạy.** Ứng viên tăng số đúng nhưng tăng gợi ý sai từ 10 lên 11 trên cùng tập dịch vụ. Chưa đạt điều kiện không tăng lỗi đã ghi trong kế hoạch. Không tự bật `AI_SPECIALTY_VERSION` hoặc nhánh triệu chứng.

`clinical_samples=0`. Các test hỏi thêm và xác nhận triệu chứng sử dụng fixture giả lập để xác minh luồng phần mềm, không xác minh chuyên môn y tế. Cần nguồn hướng dẫn và dữ liệu được duyệt cùng tập độc lập trước khi bật nhánh triệu chứng.

Tệp đi kèm gồm [tham số và kiểm định chéo](development.json), [manifest gói](manifest.json) và [kết quả cùng ma trận nhầm lẫn](evaluation.json). Trọng số giữ trong `artifacts/`, nằm ngoài Git.

## Kiểm chứng phần mềm

- Bộ AI trên PostgreSQL 18 cục bộ, encoder thật và ONNX khi test yêu cầu đã đạt 713 ca khi review trước PR, bỏ qua 2 ca cần stack demo đầy đủ và 1 phép đo benchmark tùy chọn.
- Ba tệp kiểm thử Web liên quan widget chat đạt 26 ca.
- Một ca tích hợp bổ sung dùng M3 team và ứng viên SVM 2 thật đã đi qua API tạo phiên, gợi ý khoa, xác nhận, chọn dịch vụ, nhận lịch và HANDOFF. Gửi lặp cùng request trả cùng phản hồi. Catalog, Appointment và Identity dùng HTTP fixture. Các lượt nghiệp vụ không tạo booking.
- Đo riêng 200 request messages trên phiên mới sau 20 lượt làm nóng, p95 là 219,78 ms. Mỗi request đi qua FastAPI TestClient, PostgreSQL và mô hình thật. [Tệp đo](api-measurement.json) ghi rõ phạm vi. Số này chưa gồm trình duyệt, Gateway thật, Neon hoặc mạng tới dịch vụ nghiệp vụ.
- Luồng triệu chứng, thu hồi policy giữa hai lượt, hỏi chen FAQ, từ chối và rollback phiên được kiểm tra bằng policy giả lập trong tests. Chưa có bộ triệu chứng thực tế được duyệt.


## Review trước PR

Đã bổ sung xử lý phản hồi chưa rõ khi người dùng đang xác nhận một gợi ý khoa trực tiếp. Hỏi lại có giới hạn, không tạo phản hồi rỗng hoặc tự xác nhận. Có test hồi quy cho nhánh này.

Đã đối chiếu điểm quyết định với LinearSVC của scikit-learn và kiểm tra lưu/nạp JSON giữ nguyên điểm cùng dự đoán. Toàn bộ lint và định dạng Python đạt, 26 test widget và kiểm tra TypeScript đạt.

Các số đo mô hình ở trên giữ nguyên. Tăng chất lượng test phần mềm không đồng nghĩa đã nghiệm thu chất lượng điều hướng triệu chứng. Chưa kích hoạt ứng viên, chưa duyệt policy hoặc FAQ và chưa thay đổi database online khi chuẩn bị PR.

Kiểm tra bổ sung trước PR trong Docker Linux với PostgreSQL tạm và encoder thật đạt 713 passed, 4 skipped. Các ca bỏ qua gồm hai ca cần stack demo đầy đủ và hai phép đo tùy chọn. Bộ test dùng container riêng với nguồn gắn chỉ đọc, không dùng database nhóm.
