# SVM 2 gợi ý chuyên khoa, bộ dữ liệu v2

[1.080 câu mô phỏng](specialties.csv) dùng để so sánh từ điển và mô hình gợi ý khoa từ cách gọi dịch vụ. AI soạn các câu cho đồ án dựa trên chín mã khoa trong Catalog ngày 27/12/2026. Nhóm cần rà soát lại nhãn trước khi sử dụng ngoài phạm vi thử nghiệm. Không có dữ liệu bệnh nhân trong tệp.

## Phạm vi nhãn

| Mã      | Khoa            | Tên dịch vụ trong Catalog khi đối chiếu |
| ------- | --------------- | --------------------------------------- |
| CXK     | Cơ xương khớp   | Khám cơ xương khớp                      |
| HOHAP   | Hô hấp          | Khám hô hấp                             |
| MAT     | Mắt             | Khám mắt                                |
| NGOAI   | Ngoại tổng quát | Khám ngoại tổng quát                    |
| NHI     | Nhi             | Khám nhi                                |
| NOI     | Nội tổng quát   | Khám tổng quát mẫu                      |
| TIEUHOA | Tiêu hóa        | Khám tiêu hóa                           |
| TIM     | Tim mạch        | Khám tim mạch                           |
| TMH     | Tai Mũi Họng    | Khám tai mũi họng                       |

Mỗi khoa có 30 nhóm, mỗi nhóm gồm ba cách diễn đạt có dấu và một yêu cầu không dấu. Ví dụ, nhóm `MAT-05` có “đo nhãn áp” và “kiểm tra áp lực trong mắt”. Hai câu này cùng gợi ý khoa Mắt. Catalog chỉ niêm yết “Khám mắt” tại thời điểm đối chiếu. Chatbot cần hỏi lại người dùng và chỉ hiển thị dịch vụ có trong Catalog. Không dùng các câu trong CSV để khẳng định có kỹ thuật riêng, suy khoa từ triệu chứng hay tự đặt lịch.

## Cách dùng và kiểm tra

- Chỉ đưa cột `text` vào encoder. `department_code` là nhãn đích. `group_id` chứa mã khoa nên chỉ dùng khi chia tập và thống kê. Mọi biến thể của một nhóm phải cùng thuộc tập học, hiệu chỉnh hoặc kiểm tra.
- Rà các nhóm dễ nhầm theo ngữ cảnh. “Mắt cá chân” thuộc câu hỏi về khớp. “Màng nhĩ” thuộc Tai Mũi Họng. Khi người dùng không nêu đủ thông tin để phân biệt các khoa, cần hỏi lại.
- Khi chốt bản v2, cả 1.080 câu đều khác nhau sau khi chuyển về chữ thường, bỏ dấu và chuẩn hóa khoảng trắng bằng [`fold`](../../../app/nlu/departments.py). Không câu nào trùng [bộ ý định v1](../../intents/v1/intents.csv) theo cách này. Có 30 câu trùng với các bản nháp chuyên khoa và bộ demo cũ sau chuẩn hóa. Tránh gộp các tệp cũ vào v2.
- Bước rà soát trước khi chia tập đã phát hiện một số từ dễ nhầm khi tra từ điển. Số đo trên v2 phản ánh quá trình phát triển. Cần thêm bộ câu độc lập do người dùng cung cấp và các ca ngoài phạm vi để đánh giá trước khi triển khai.
