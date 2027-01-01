# Dữ liệu và gói mô hình SVM 2 r4

Cập nhật 01/01/2027. r4 hoàn thiện hợp đồng gói và khả năng tái lập, giữ thuật toán MiniLM chung + LinearSVC. Không train lại để tăng điểm. Trọng số, bias, vector trung bình, từ điển khôi phục dấu, C và các ngưỡng của r3 được giữ nguyên. Kết quả r3 là số đo phát triển, không phải kiểm định lâm sàng.

## Dữ liệu

Bộ gốc có 820 train, 124 validation và 232 test. Thêm 170 mẫu NAV từ 18 route chỉ vào train, thành 990 train. Trong 170 mẫu có 146 nhãn khoa và 24 ASK_MORE. Có câu lựa chọn và câu ghép hai lượt, không gọi là 170 bệnh nhân hoặc ca độc lập.

Bộ 88 câu triệu chứng giữ nguyên nội dung. Bộ kiểm tra nay bắt buộc manifest đúng checksum và số dòng, không trùng nội dung sau chuẩn hóa, không trùng family_id với train/validation/test/NAV và không có họ mang nhiều nhãn. Kiểm tra này không tự phát hiện hết các câu gần nghĩa mang mã họ khác nhau. Cần người rà ngữ nghĩa. Vì đã xem trong phát triển, không dùng từ độc lập để mô tả đánh giá thực tế.

Policy hiện mang DRAFT, GROUP_AUTHORED_UNVALIDATED và clinically_validated=false. Đã bỏ ID và thời điểm người duyệt mẫu. APPROVED vẫn đòi thông tin duyệt. Bản nháp không nạp mặc định. Nghiên cứu phải bật cả AI_SPECIALTY_SYMPTOMS_ENABLED và AI_SPECIALTY_RESEARCH_ENABLED; dữ liệu huấn luyện từ bản nháp đòi --research. Đây không phải chứng nhận nội dung y tế an toàn.

## Hợp đồng gói

Mỗi gói có manifest.json, specialty-model.json, policy khi có và các kết quả đi kèm. Trọng số dùng JSON với thứ tự nhãn và kích thước được kiểm tra. Không cần đổi sang joblib cho SVM 2.

Manifest r4 có preprocessing_version, pipeline_sha256, encoder_revision, code_commit, source_dirty, phiên bản numpy/scikit-learn, các tham số đã chọn và checksum từng tệp. code_commit là mốc nền khi source_dirty=true; không coi đó là toàn bộ mã chưa commit. Fingerprint pipeline mới là kiểm tra mã tiền xử lý đang dùng. Quy tắc chuẩn hóa xuống dòng giúp chuyển Windows/Linux nhất quán.

Runtime từ chối thiếu/thừa tệp, sai checksum, encoder, nhãn, phiên bản biến đổi hoặc thư viện. Hàm kiểm tra gói không xác nhận người gửi đáng tin. Chỉ nhập gói từ thành viên được xác minh qua kênh nhóm.

Gói v3 gốc được giữ cách biến đổi cũ trong specialty_legacy.py. Các gói v3 không ghi rõ phép biến đổi chỉ được runtime nạp tự động nếu đúng checksum của bản gốc đã biết. Không đoán rằng mọi gói svm2-v3 đều dùng cùng tiền xử lý. r3 chưa ghi phiên bản phải được đóng lại với nguồn gốc và so sánh dự đoán như lần r4 này.

Mã schema specialty-release-v4 là phiên bản hợp đồng gói. Đây không phải một thuật toán SVM mới. Corpus vẫn ở data/specialties/v3 và các kết quả cũ giữ nguyên.

## Train và kiểm tra

Trong services/ai, sau khi cài đúng requirements-encoder.txt và chuẩn bị encoder:

```powershell
python -m training.train_specialty_v3 --run ma-run-moi --policy data/specialties/v3/navigation-policy.json --facility HQH-DEV --research --symptom-eval data/specialties/v3/symptom-eval.csv
python -m training.package_specialty check artifacts/candidates/specialty/ma-run-moi
python -m training.package_specialty export artifacts/candidates/specialty/ma-run-moi --output ma-run-moi.zip
python -m training.package_specialty install ma-run-moi.zip --root artifacts/releases/specialty
```

Mỗi run dùng ID mới. Không ghi đè release đã cài. Installer kiểm tra trước, từ chối đường dẫn vượt thư mục, symlink, tệp lạ, tệp trùng hoặc gói quá lớn. Copy ra thư mục thường giúp tránh ACL riêng của thư mục tạm Windows làm Docker không đọc được mô hình.

Cài gói không tự đổi biến môi trường, không duyệt nội dung và không kích hoạt registry.

## Bàn giao toàn bộ chatbot

ZIP riêng SVM 2 cần M3, FAQ, MiniLM và mã nguồn tương thích. Có thể tạo ZIP chung khóa đúng các thành phần:

```powershell
python -m training.chatbot_bundle export artifacts/releases --intent quan-m3-web-demo-20270101 --specialty quan-svm2-r4-20270101 --faq faq-web-draft-v1 --rules rules-v1 --faq-preview --output HQH-Care-chatbot.zip
python -m training.chatbot_bundle install HQH-Care-chatbot.zip
```

ZIP chung có README.md, chatbot-lock.json và checksum của M3, SVM 2, FAQ. Không chứa .env, mật khẩu, hồ sơ bệnh nhân, lịch sử chat hoặc CSV train. Trọng số MiniLM lớn được chia sẻ riêng đúng revision. Installer không unpickle M3 và không ghi database. Runtime chỉ nạp M3 sau khi đối chiếu với registry tin cậy.

Dừng riêng AI trước khi cài trên máy nhận, cập nhật source và thư viện, nhập ZIP, đọc README rồi cấu hình. Thiết lập AI_RELEASE_DIR, facility, database riêng tư và encoder như hướng dẫn của nhóm. Không gửi .env qua ZIP.

## Chọn phiên bản theo máy

AI_INTENT_VERSION đặt phiên bản M3 đã đăng ký cần nạp trên máy này. Để trống thì giữ hành vi cũ, đọc bản active chung. Pin phiên bản không tự publish hoặc activate và không bỏ kiểm tra hash, phụ thuộc hoặc quyền truy cập. Release được pin phải tồn tại trong cùng registry.

Khi pin, readiness xác nhận đúng release đã đăng ký và các nguồn FAQ/Identity/Catalog/Appointment; việc người khác đổi active không làm máy tự nạp một gói chưa có. Đây là lựa chọn local của operator, không phải phân quyền mới.

Quy trình nhóm: xuất một bộ đã kiểm tra, mỗi máy nhập và preflight, pin cùng các phiên bản rồi bật AI. Chỉ đổi active chung khi nhóm đã thống nhất và tất cả máy có đúng gói. Không dùng lệnh SQL sửa hash để ép nạp.

## Rollback và giới hạn

Giữ gói cũ. Đổi AI_INTENT_VERSION, AI_SPECIALTY_VERSION, FAQ/rules/encoder về bộ tương thích và khởi động lại AI. Nếu quay về code chưa hiểu navigation mới, dùng reset_specialty_context theo hướng dẫn hiện có trước khi phục vụ. Không xóa lịch sử chat.

r4 không giải quyết các lỗi FE giữ thẻ đã thu hồi hoặc UX gặp 409; đó là phạm vi review riêng. Chưa có bộ đánh giá ngoài thực tế hoặc xác nhận chuyên môn cho triệu chứng. Không tự bật nhánh này chỉ vì checksum hợp lệ.
