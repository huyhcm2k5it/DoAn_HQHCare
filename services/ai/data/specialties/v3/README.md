# Bộ phát triển chuyên khoa v3

Bộ 1.176 câu mô phỏng mở rộng từ v2 để kiểm tra nhãn cần hỏi thêm và ngoài phạm vi. Giữ 1.080 câu dịch vụ và phần chia của từng họ v2. Thêm 12 họ cần hỏi thêm và 12 họ ngoài phạm vi, mỗi họ 4 câu. Các câu ngoài phạm vi gồm yêu cầu ngoài nghiệp vụ và một số khoa hiện chưa thuộc chín khoa Catalog của bộ v2.

| Tập | Tổng câu | Câu dịch vụ | Câu bổ sung |
| --- | ---: | ---: | ---: |
| Train | 820 | 756 | 64 |
| Validation | 124 | 108 | 16 |
| Test phát triển | 232 | 216 | 16 |

Nhãn gồm 9 mã khoa, `ASK_MORE` và `OUT_OF_SCOPE`. Câu cần hỏi thêm không có khoa mặc định. Bộ này **chưa có câu triệu chứng được người có chuyên môn duyệt**. Không dùng nó để công bố độ chính xác phân luồng triệu chứng.

Các câu bổ sung do nhóm công cụ soạn để phát triển. Chúng có cấu trúc tương tự trong từng họ. Họ được giữ nguyên trong một tập, nhưng bộ kiểm tra đã được dùng trong quá trình phát triển. Cần thêm câu độc lập, cách gọi tự nhiên và rà soát nhãn trước khi nghiệm thu.

`samples.csv` và `manifest.json` được kiểm tra checksum, nhãn, trùng văn bản sau chuẩn hóa và họ chồng lấn. Không sửa trực tiếp bộ đã có số đo. Tạo phiên bản mới khi thay dữ liệu. `training.prepare_specialty_v3` là công cụ tái tạo ban đầu và sẽ từ chối ghi đè bộ hiện có.

Gói hướng dẫn được duyệt có thể cung cấp thêm câu triệu chứng cho **train** bằng tùy chọn `--policy` của lệnh train v3. Những câu đó phải đúng cơ sở, còn hiệu lực và không trùng văn bản của các tập đã khóa. Mã họ được tạo theo route. Việc rà trùng ý nghĩa vẫn cần người duyệt. Không dùng mẫu lấy từ phản hồi người bệnh khi chưa kiểm tra quyền và khử định danh.

Xem [kế hoạch](../../../docs/SVM2_MO_RONG_README.md) và [hướng dẫn chạy](../../../training/README.md).

Manifest của lần đo v3 được giữ nguyên byte bằng .gitattributes để checksum trong bằng chứng phát triển khớp trên Windows và Linux. CSV dùng LF. Không tự đổi kiểu xuống dòng của manifest đã khóa.
