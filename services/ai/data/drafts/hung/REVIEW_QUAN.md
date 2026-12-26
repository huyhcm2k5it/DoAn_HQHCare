# Hưng đối chiếu bản nháp của Quân

Đây là kết quả kiểm tra ngoại tuyến và đề xuất để Hưng trao đổi với Quân. Giữ nguyên bốn tệp nguồn, trạng thái `needs_review` và nguồn `ai_draft_quan`. Chưa xác nhận dữ liệu chính thức.

| Bản nháp | Số dòng | SHA-256 rút gọn sau khi chuẩn hóa xuống dòng LF |
| --- | ---: | --- |
| [quan.csv](../quan/quan.csv) | 320 | `283b6a0d6d09` |
| [specialties.csv](../quan/specialties.csv) | 56 | `b5e70a6179c1` |
| [faq.csv](../quan/faq.csv) | 16 | `5f280502547f` |
| [dialogues.csv](../quan/dialogues.csv) | 33 | `bbf4c746b334` |

## Cần xử lý trước khi khóa bộ đánh giá

**Chọn nhầm lịch.** [Hàm chọn thẻ](../../../app/nlu/slots.py) đọc “hai” trong “hai lịch” hoặc “hai thẻ” thành vị trí số 2 ở cả tám biến thể của hai họ bên dưới. Khi thử câu đầu mỗi họ qua [bộ điều phối](../../../app/dialogue/fsm.py), cả luật M0 và thử với nhãn gán sẵn đều chuyển nhầm thẻ.

| Mã | Thẻ có hiệu lực | Mong đợi | Quan sát |
| --- | --- | --- | --- |
| QD-SELECT_OPTION-9-1, “chốt phương án rẻ hơn trong hai lịch” | D 250 nghìn, C 280 nghìn | D | Chuyển C |
| QD-SELECT_OPTION-10-1, “lấy lịch sớm hơn trong hai thẻ” | C 17:30, D 18:00 | C | Chuyển D |

Giữ nhãn `SELECT_OPTION`. Thử đảo thứ tự hai thẻ và thêm trường hợp đồng giá hoặc trùng giờ. Nếu không xác định được duy nhất một thẻ, hỏi lại trước khi chuyển trang. Các họ 4–7 chọn theo giờ, vị trí đầu, giữa hoặc cuối cũng chưa lấy được chỉ số khi chỉ chạy bộ tách hiện tại.

**Rủi ro trùng họ giữa các tập.** Ghép thử ba bản nháp bằng `prepare(..., demo=True)` và `partition(..., seed=42)` trong bộ nhớ. Mã họ không giao nhau nhưng có những cách hỏi gần như tương đương nằm ở hai tập. Đối chiếu cả họ trước khi gộp mã, sau đó chia lại và kiểm tra số lượng mỗi nhãn.

| Ý chính | Họ của Quân ở tập học | Họ của Huy ở tập khác |
| --- | --- | --- |
| Tiền khám da | QD-ASK_PRICE-2 | HD-ASK_PRICE-10 ở tập kiểm thử |
| Tầng của khu khám mắt | QD-ASK_LOCATION-2 | HD-ASK_LOCATION-01 ở tập kiểm thử |
| Chọn thẻ thứ ba | QD-SELECT_OPTION-3 và 8 | HD-SELECT_OPTION-08 ở tập kiểm thử |
| Bỏ giới hạn phí | QD-UPDATE_REQUEST-4 | HD-UPDATE_REQUEST-01 ở tập hiệu chỉnh. Kiểm tra thêm điều kiện giữ ngày. |

## Đối chiếu 33 hội thoại

Đã chạy 66 lượt theo [mô tả của Quân](../quan/README.md). Mỗi ca bắt đầu với khoa, dịch vụ và ngày 21/05/2027 đã chọn. Dùng [lịch mẫu A–D](../../../tests/README.md), thời điểm 12 giờ ngày 20/05/2027 tại Việt Nam, chưa đặt ưu tiên, chưa giới hạn giờ và phí. Giả lập Catalog và việc kiểm tra lại thẻ thành công. Dùng bộ lọc và [hàm xếp lịch](../../../app/reco/rank.py) của dự án. Hàm dự đoán trả nhãn trong CSV khi bộ điều phối gọi đến.

- Thứ tự và hành động khớp 33 lần đưa thẻ, 22 lần chuyển đúng thẻ và 11 lần dừng. Đây là kết quả thử logic với dữ liệu giả lập.
- **27 lượt đầu lệch ý định.** QD-C1–3, C7–12 và C16–33 có lời mở đầu “Sau…”, “Từ…” hoặc “Ưu tiên…”. Bộ điều phối gán `FIND_SLOT` trước khi hỏi bộ phân loại. CSV ghi `UPDATE_REQUEST` vì đã có lượt tìm trước. Cần kiểm tra riêng ý định và trạng thái kể cả khi danh sách thẻ đúng.
- Ghi rõ trạng thái trước lượt đầu ở từng ca khi ghép bộ chung. Cân nhắc thay một số ca lặp cùng khuôn bằng ca mơ hồ hoặc lỗi nguồn sau khi phân đủ sáu nhóm nghiệm thu. Không tự đổi đáp án theo kết quả hiện tại.

## Góp ý về câu chữ và căn cứ

- **Ý định.** Đủ tám nhãn, mỗi nhãn mười họ bốn câu. Chín câu có đuôi “không được không?” gồm QD-ASK_PRICE-3-4, 6-4, 9-4 và QD-ASK_SERVICE-2-4, 3-4, 4-4, 5-4, 7-4, 8-4. Ví dụ có thể đổi QD-ASK_PRICE-3-4 thành “Đi khám tim mạch cuối tuần có phải trả thêm tiền không ạ?” QD-STOP_OR_RESET-2-2 lặp “cho mình giúp mình”, có thể viết “Bạn ngừng tra giờ khám giúp mình nhé.”
- **Chuyên khoa.** Đủ 14 họ, mỗi họ bốn cách gọi. Ghép ba bản nháp được 112/16/32 câu và không có họ giao nhau. QD-S9 “kiểm tra móng” nên làm rõ là dịch vụ khám móng tay hoặc chân. Huy đối chiếu mã với Catalog trước khi chốt.
- **FAQ.** Tìm thấy cả 16 mã tham chiếu trong [tài liệu UC](../../../../../docs/HQH_Care_UC_9_Service_v5_20261017.md). QD-F10 nên thêm bước kiểm tra lý do hủy theo UC-04.1 và [màn hình chi tiết lịch](../../../../../apps/web/src/features/appointment/pages/AppointmentDetail.tsx). Gợi ý “Mở chi tiết lịch hẹn, chọn Hủy lịch nếu còn đủ điều kiện, kiểm tra lý do rồi bấm Xác nhận hủy lịch.” QD-F5 cần phân biệt bảng giờ trên Web với thẻ của trợ lý ở HD-F10. QD-F12 hỏi người tiếp nhận, HNG-F09 hỏi vị trí quầy.
- **Trước khi lập chỉ mục.** Bổ sung cơ sở, phiên bản và thời hạn áp dụng cho từng mục sau khi nhóm thống nhất. Tách 32 truy vấn của Quân ra khỏi nội dung được lập chỉ mục và khỏi tập chọn ngưỡng.
