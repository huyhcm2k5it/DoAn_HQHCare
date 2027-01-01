# Gói tương thích r4

quan-svm2-r4-20270101 đóng lại r3 với phiên bản tiền xử lý rõ ràng, checksum, trạng thái dữ liệu trung thực và hợp đồng runtime. Không train lại. Tham số học, thứ tự nhãn và ngưỡng giữ nguyên.

Đã chạy lại bằng MiniLM thật trên 232 câu kiểm tra chung và 88 câu triệu chứng, đầu ra và ma trận nhầm lẫn trùng r3. verification.json ghi kiểm chứng và hash ZIP. Macro-F1 trên 9 khoa dịch vụ vẫn là 83,31%, trên 72 câu triệu chứng có khoa là 69,03%. Không diễn giải thành tỷ lệ đúng trên mọi yêu cầu.

clinical_samples=0 vì chưa có kiểm định lâm sàng. navigation_training_samples=170 gồm 146 nhãn khoa và 24 ASK_MORE. Policy DRAFT không có ID người duyệt mẫu. Hai cờ triệu chứng và nghiên cứu mặc định false.

code_commit là mốc nền khi source_dirty=true. Fingerprint pipeline kiểm tra code thực tế, không khẳng định các thay đổi đã được commit/push.

JSON development/evaluation giữ số liệu r3, không phải một lượt train mới. Cần tập độc lập và duyệt chuyên môn trước khi sử dụng thực tế. Xem [hướng dẫn gói](../../MODEL_PACKAGING.md).
