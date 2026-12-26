# Phiếu rà soát dữ liệu của Hưng

Hưng đã đồng ý với sáu giả định mô phỏng, hai chỉnh sửa câu hỏi và việc giữ V52 để thử hỏi lại. Dữ liệu vẫn giữ nguồn `ai_draft_hung` và trạng thái `needs_review` để Huy kiểm tra chéo. Chưa đưa FAQ vào chỉ mục.

## 1. Quyết định của Hưng cho bản nháp v1

| Mã | Điểm đã đối chiếu | Quyết định |
| --- | --- | --- |
| [HNG-F01, F04](faq.csv) | Cơ sở mô phỏng yêu cầu giấy tờ tùy thân của người khám và mã hẹn. Người đã trả trực tuyến không cần in biên nhận. | Giữ hai giả định này cho bản mô phỏng. Chưa có căn cứ để hướng dẫn riêng cho trẻ em hoặc yêu cầu bản gốc. |
| [HNG-F09–12](faq.csv) | Đứng ở cửa chính nhìn vào, bên phải là tiếp nhận, bên trái là thu ngân. Nhà thuốc cạnh cửa phụ phía thu ngân. Khu lấy mẫu ở tầng trên, ra thang máy rẽ trái. | Dùng chung sơ đồ này cho bốn câu. Trong F11, đổi “lên tầng 1” thành “lên một tầng từ tầng trệt (tầng 1)” để tránh nhầm cách gọi tầng. |
| [HNG-T08, T14](faq_test.csv) | T08 trước đây hỏi in hóa đơn, T14 hỏi mã hẹn hết hạn. | Đã sửa T08 thành “Không có máy in ở nhà, em thanh toán qua mạng rồi thì có phải in biên nhận để trình quầy không?” và T14 thành “Lịch khám đã báo hết hạn thì quầy còn nhận mình ko?” Giữ nguyên đáp án HNG-F04 và HNG-F07. |
| [HNG-V52](faq_validation.csv) | “Muốn đổi giờ vừa chọn thì vào đâu để chọn lại nhỉ?” có thể nói về giờ đang chọn hoặc lịch đã đặt. HD-F13 chỉ giải thích thẻ cũ sau khi đổi bộ lọc. | Giữ câu mơ hồ để thử hỏi lại “Bạn đang chọn giờ trên thẻ gợi ý hay muốn đổi một lịch đã đặt?” Nếu người dùng vẫn đang chọn giờ, chỉ dùng HD-F13 khi họ đã đổi điều kiện tìm. |

Các giả định [MP-01 đến MP-06](README.md) chỉ dùng cho cơ sở mô phỏng. Giữ bản kiểm thử tách khỏi việc chọn ngưỡng và sửa hệ thống. Xem thêm [đối chiếu phần Quân](REVIEW_QUAN.md).

## 2. Các tình huống cần đưa ra họp nhóm

Giữ nguyên các câu tự nhiên dưới đây để thử lại sau khi nhóm sửa bộ xử lý. Không đổi nhãn theo dự đoán sai.

| Mã trong [intent_examples.csv](intent_examples.csv) | Kết quả quan sát | Mong đợi |
| --- | --- | --- |
| HNG-SELECT_OPTION-03-1 | “Hai lịch cùng giá 280k ở trên thì tôi lấy giờ muộn hơn.” Với ba thẻ A, B, C, hệ thống chuyển thẻ B giá 300 nghìn vì đọc “hai” như vị trí 2. | A và C cùng giá 280 nghìn. C muộn hơn. Nếu chưa so sánh được, hỏi lại. |
| HNG-SELECT_OPTION-09-1 | “Mấy lịch trên có đúng một suất dưới 250k, em lấy suất đó.” Hệ thống chuyển thẻ A dù không có thẻ nào dưới 250 nghìn. | Không lấy “một” làm vị trí thẻ. Khi danh sách khác mô tả, yêu cầu người dùng chọn lại. |
| HNG-STOP_OR_RESET-11-2 | “Tạm ngưng tra lịch, đừng xóa mấy mục mình vừa lọc nha.” Hệ thống xóa điều kiện. | Tạm dừng và giữ bộ lọc. |
| HNG-STOP_OR_RESET-12-4 | “Bỏ toàn bộ yêu cầu cũ” chỉ làm tạm dừng khi gán sẵn nhãn. | Xóa toàn bộ điều kiện. |
| HNG-UPDATE_REQUEST-04-2 | “Gỡ điều kiện về giờ và giá” chỉ xóa giờ. | Xóa cả mốc giờ và trần phí, giữ ngày, khoa, dịch vụ và ưu tiên. |

**Quy tắc tìm lịch chạy trước bộ phân loại.** Dù cung cấp nhãn đúng cho hàm dự đoán, [bộ điều phối](../../../app/dialogue/fsm.py) vẫn có thể tự chọn `FIND_SLOT` trước khi gọi hàm đó. Khi thử riêng với dữ liệu giả lập, các trường hợp sau đã đi vào nhánh tìm lịch.

- [HNG-C01 lượt 2 và HNG-C18 lượt 1](dialogues.csv) lần lượt hỏi cách sao chép “mã đặt lịch” và hỏi đường “Từ sảnh…”. Lượt đầu cần trả HNG-F02, lượt sau cần trả HNG-F11. Thực tế lần lượt hỏi thêm dịch vụ và đưa lại các thẻ lịch.
- [HNG-F09, F11, F16](faq.csv) đều bắt đầu bằng “Từ” hoặc “Sau”. Khi gửi nguyên văn ở phiên trống, hai câu chỉ đường trả `ASK_MISSING_SLOT`, câu hỏi về xét nghiệm trả `ASK_CLARIFICATION`. Cả ba đều bỏ qua nhánh FAQ.
- 8 trong 40 câu `HNG-STOP_OR_RESET` trả lại thẻ ở trạng thái S1. Các đuôi mã là `03-1`, `06-1`, `08-2`, `09-1`, `10-1`, `13-1`, `13-3`, `15-3`. Rà các cụm “tìm lịch”, “tìm giờ” trong câu dừng hoặc đặt lại.

**Khi ghép chuyên khoa.** [specialties.csv](specialties.csv) đủ 13 họ, đúng mã phân công. Cần Huy xác nhận tên khoa trong Catalog vì dữ liệu mẫu có tiền tố `DEMO `. Quân đối chiếu nhãn và tên dịch vụ trước khi gộp. Xem thêm [ghi chú về bộ dữ liệu](README.md).

## 3. Phạm vi đã kiểm tra

- Sáu CSV đủ 513 dòng. Ghép thử trong bộ nhớ cho 960 câu ý định chia 672/144/144 và 160 câu chuyên khoa chia 112/16/32. Các mã họ không giao nhau giữa các tập. Những họ gần nghĩa khác mã vẫn cần rà theo [danh sách đối chiếu](README.md).
- Đủ 48 FAQ và 96 câu kiểm thử khi tính cả ba người. 60 câu hiệu chỉnh gồm 48 câu có đáp án, 6 câu mơ hồ và 6 câu ngoài phạm vi. Không thấy câu kiểm thử trùng nguyên văn sau chuẩn hóa với tập hiệu chỉnh. Chưa chấm điểm truy xuất.
- Đối chiếu 79 lượt chat và 9 lần gửi góp ý với đáp án, trạng thái, điều kiện lọc và lược đồ dữ liệu. Các ca cố ý gửi sai quyền hoặc quá dài phải bị từ chối. Kết quả HTTP, lịch sử phản hồi và luồng hỏi lại còn cần kiểm thử tích hợp.
- Thử từng tin độc lập với [bộ điều phối](../../../app/dialogue/fsm.py) lúc 12 giờ ngày 20/05/2027 giờ Việt Nam. Dùng [lịch mẫu](../../../tests/README.md), [các trạng thái trong README](README.md), Catalog và FAQ giả lập, mô phỏng kiểm tra thẻ thành công. Với hai câu chọn thẻ, kết quả giống nhau khi dùng [luật M0](../../../training/rules.py) và khi cung cấp nhãn đúng. Ca dưới 250 nghìn cố tình dùng danh sách không khớp lời người dùng để kiểm tra khả năng hỏi lại. Không gọi dịch vụ thật, giữ chỗ hoặc ghi dữ liệu vào Neon.
