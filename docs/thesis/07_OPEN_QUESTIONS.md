# Câu hỏi mở và thứ tự phân tích chuyên sâu

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · [01](01_SYSTEM_ARCHITECTURE.md) · [02](02_TECHNOLOGY_STACK.md) · [03](03_CODEBASE_MAP.md) · [04](04_FUNCTIONAL_INVENTORY.md) · [05](05_KNOWLEDGE_MAP.md) · [06](06_THESIS_READINESS.md) · **07**

Tất cả câu hỏi dưới đây đang **chưa xác minh (C)**. Cột căn cứ chỉ ra lý do đặt câu hỏi từ mã và cấu hình hiện tại **(X)**. Mức ưu tiên, người phù hợp để xác nhận và bằng chứng đề nghị là **S**. Có thể đóng một câu hỏi bằng xác nhận có căn cứ, kết quả thực nghiệm, hoặc quyết định loại khỏi phạm vi kèm giới hạn ghi trong báo cáo.

## 1. Chốt phạm vi và nghiệp vụ

| Mã | Câu hỏi | Căn cứ | Người xác nhận và bằng chứng cần có |
|---|---|---|---|
| Q01 · P0 | Bản nào sẽ được bảo vệ và máy demo đang dùng bản nào? | [00](00_PROJECT_OVERVIEW.md) ghi nhận `ef2d022`, migration đã được Git theo dõi và ba file có thay đổi chú thích. | Sinh viên đối chiếu mã bản dựng, dấu vân tay file, schema và cấu hình hiệu lực đã ẩn giá trị riêng. |
| Q02 · P0 | Đơn vị áp dụng, quy trình mượn hiện tại, quy mô và mục tiêu đo được là gì? | [KioskUI](../../kiosk/ui/kiosk_app.py) và [TransactionsService](../../backend/src/transactions/transactions.service.ts) thể hiện quy trình trong phần mềm. Quy mô và số liệu nền cần xác nhận riêng. | Sinh viên cùng đơn vị sử dụng lập quy trình trước/sau, số liệu nền, phạm vi và điều kiện nghiệm thu. |
| Q03 · P0 | Có cho xác nhận bằng tích chọn? Trả thiếu có bắt buộc đóng phiếu và ghi mất ngay? Trường hợp nào được hủy? | [submit_transaction](../../kiosk/ui/kiosk_app.py), [processReturn và cancel](../../backend/src/transactions/transactions.service.ts). | Đơn vị sử dụng duyệt bảng kết quả từng món, điều kiện khiếu nại, người có quyền hủy và cách kiểm kê. Đối chiếu T1. |
| Q04 · P0 | Một giảng viên chỉ có một phiếu active trong toàn hệ thống hay mỗi tòa? Có ngoại lệ trả khác tòa hoặc thiếu tham chiếu? | [createBorrow](../../backend/src/transactions/transactions.service.ts) kiểm tra active theo giáo viên, [ReturnDto](../../backend/src/transactions/dto/return.dto.ts) có trường tùy chọn. | Người phụ trách nghiệp vụ chốt phạm vi và ma trận yêu cầu hợp lệ cho mọi client. |
| Q05 · P0 | Khi hai kiosk cùng xác nhận offline rồi server bác một lệnh, ai đối soát và thông báo cho người mượn? | [flush_pending_queue](../../kiosk/core/data_manager.py), [get_conflicts](../../kiosk/core/offline_store.py). | Đơn vị vận hành mô tả bước nhận biết, kiểm kho, xử lý phiếu liên quan, lưu vết và tiêu chí kết thúc. Cần ví dụ T3. |
| Q06 · P1 | Đơn vị sử dụng muốn tính quá hạn và xếp hạng theo kỳ nào? CSV có cần giới hạn theo bộ lọc đang chọn? | [Web Admin](../../web_admin/index.html) tính quá hạn ở trình duyệt và xuất CSV từ toàn bộ cache. [Kiosk](../../kiosk/core/data_manager.py) lấy tối đa 100 giao dịch trước khi lọc theo tòa. | Người quản lý chốt công thức với bộ dữ liệu nhỏ gồm phiếu hủy, phiếu offline và giao dịch khác tòa. |
| Q07 · P1 | Admin, SuperManager, Manager và người vận hành Web Admin được dùng thực tế ở đâu? Chức năng nào chỉ phục vụ demo? | [04 · B04–B06 và E](04_FUNCTIONAL_INVENTORY.md), [module backend](../../backend/src/app.module.ts) và [Web Admin](../../web_admin/index.html). | Sinh viên lập bảng vai trò × chức năng × giao diện, ghi riêng thao tác bằng CLI và trình diễn mô phỏng. |

## 2. Chốt thuật toán và dữ liệu

| Mã | Câu hỏi | Căn cứ | Bằng chứng cần có |
|---|---|---|---|
| Q08 · P0 | Vì sao chia nhóm theo tên hiển thị? Ngưỡng nhận diện, chống đăng ký trùng và tham số cấu hình đã được chọn và đánh giá thế nào? | [match_face](../../kiosk/ai/face_engine.py), [kiosk/core/config.py](../../kiosk/core/config.py), [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py), [kiosk/cli/scan_face_teacher.py](../../kiosk/cli/scan_face_teacher.py). | Người phát triển giải thích chủ ý. Đối chiếu tập hiệu chỉnh độc lập và T4. Nếu chưa đo, ghi là quy tắc hiện có. |
| Q09 · P0 | Gallery sử dụng trong demo được tạo từ đâu? Có vector tổng hợp, ảnh trùng, mã không còn active hoặc trùng ảnh truy vấn không? | [tools/benchmark/extract_celeba_db.py](../../tools/benchmark/extract_celeba_db.py) và [tools/benchmark/clean_and_rebuild_real_db.py](../../tools/benchmark/clean_and_rebuild_real_db.py) xử lý ảnh lỗi khác nhau. | Người chuẩn bị dữ liệu cung cấp quy trình tạo, phiên bản, số danh tính và vector theo nguồn, số mẫu bị loại. Chỉ báo cáo số tổng hợp. |
| Q10 · P0 | Có quyền sử dụng dữ liệu cho đánh giá và trình chiếu không? Ai quản lý ảnh, vector, thời hạn lưu và thu hồi bản sao? | [backend/src/teachers/teachers.controller.ts](../../backend/src/teachers/teachers.controller.ts), [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py), [kiosk/ai/remove_teacher_embedding.py](../../kiosk/ai/remove_teacher_embedding.py). | Người quản lý dữ liệu xác nhận phạm vi được phép, quy trình xóa và kiểm tra các bản sao bằng T7. |
| Q11 · P0 | Đề tài đánh giá phát hiện mặt, nhận dạng 1:N hay cả hai? Cần đạt mức nào trong điều kiện nào? | [tools/benchmark/test_accuracy.py](../../tools/benchmark/test_accuracy.py) đếm vùng mặt, [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) trả danh tính. | Sinh viên và người hướng dẫn chốt chỉ số, mẫu số, tình huống người lạ, cách xử lý timeout và quy trình T4 trước khi đo. |
| Q12 · P1 | Có yêu cầu phân biệt người thật với ảnh trình chiếu hay bảo đảm chỉ một người trước camera không? | [CameraThread.run](../../kiosk/ui/kiosk_app.py) chọn vùng lớn nhất. Chưa thấy bước liveness trong đường gọi khảo sát. | Người hướng dẫn xác nhận phạm vi. Nếu không đánh giá, ghi giới hạn và tránh tuyên bố chống giả mạo. |

## 3. Chốt triển khai, vận hành và phép đo

| Mã | Câu hỏi | Căn cứ | Bằng chứng cần có |
|---|---|---|---|
| Q13 · P0 | Máy nào chạy API, PostgreSQL, Python đăng ký, trình duyệt và kiosk? Camera và đầu đọc gắn vào máy nào? | [scripts/start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [scripts/sync_and_run.sh](../../scripts/sync_and_run.sh), [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts). | Người vận hành vẽ sơ đồ vật lý không ghi địa chỉ riêng, thống kê OS, JetPack nếu có, Python, Node, thư viện, DB và thiết bị. |
| Q14 · P0 | Loại thẻ và đầu đọc thật là gì? Web Admin có đọc được khi kiosk đang sử dụng cùng đầu đọc I2C? | [kiosk/iot/src/pn532_i2c.c](../../kiosk/iot/src/pn532_i2c.c) yêu cầu tối đa một target, [main.c](../../kiosk/iot/src/main.c) dừng sau một UID với `--once`. [Backend](../../backend/src/equipments/equipments.service.ts) truyền cờ này và chờ tối đa 15 giây. | Đối chiếu model thiết bị, giao tiếp thực, quy tắc mã hóa UID và biên bản T6. |
| Q15 · P0 | Môi trường demo có bật kiểm soát API không? Ai được đọc dữ liệu khuôn mặt và thực hiện thao tác quản trị? | [bootstrap](../../backend/src/main.ts), [apiFetch](../../web_admin/index.html), [kiosk/core/api_client.py](../../kiosk/core/api_client.py). | Người vận hành xác nhận trạng thái bật/tắt và ranh giới mạng. Ma trận T7 dùng tài khoản và dữ liệu thử, không ghi thông tin xác thực. |
| Q16 · P1 | Thời gian offline cho phép là bao lâu? Có chấp nhận hồ sơ hoặc thẻ quản lý đã bị khóa nhưng cache cũ vẫn còn không? | [should_use_local_store](../../kiosk/core/data_manager.py), [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [_enter_manager_mode](../../kiosk/ui/kiosk_app.py). | Người phụ trách nghiệp vụ xác định thời hạn dữ liệu, giới hạn hành động và tình huống dừng phục vụ. Đối chiếu T3 và T7. |
| Q17 · P1 | Schema DB đích do migration hay synchronize tạo? Mã tòa trên kiosk đã khớp dữ liệu chưa? | [backend/src/app.module.ts](../../backend/src/app.module.ts), [backend/src/database/seed.ts](../../backend/src/database/seed.ts), [kiosk/core/config.py](../../kiosk/core/config.py). | Người triển khai lập bảng schema thực tế, lịch sử migration, cách khôi phục và kết quả T8. |
| Q18 · P1 | Kiosk và Web Admin trỏ tới máy chủ nào? PUT từ trình duyệt và các thao tác CLI có hoạt động trong cấu hình đó không? | [Kiosk](../../kiosk/core/config.py) và [Web Admin](../../web_admin/index.html) chọn URL riêng. [backend/src/main.ts](../../backend/src/main.ts) không liệt kê PUT trong CORS. [Phụ lục route](04_FUNCTIONAL_INVENTORY.md), [kiosk/cli/scan_rfid_equipment.py](../../kiosk/cli/scan_rfid_equipment.py). | Người kiểm thử phân biệt client dùng route nào, cùng origin hay khác origin, kết quả thực của các luồng cần dùng. |
| Q19 · P1 | Có bằng chứng nào về độ trễ, tính ổn định chạy dài và tải nhiều người dùng trên máy đích? | [CameraThread](../../kiosk/ui/kiosk_app.py), [match_face](../../kiosk/ai/face_engine.py), [loadReports](../../web_admin/index.html). | Người kiểm thử nộp điều kiện đo, số phiên, phân vị, lỗi và giới hạn tải từ T5. Ghi riêng các phép đo chưa có. |
| Q20 · P1 | Phần nào do sinh viên thiết kế, phần nào kế thừa, phần nào chỉ gọi thư viện? Có căn cứ cho lựa chọn thay thế nào? | [02](02_TECHNOLOGY_STACK.md), [03](03_CODEBASE_MAP.md), [FaceEngine](../../kiosk/ai/face_engine.py) và [KioskDataManager](../../kiosk/core/data_manager.py). | Sinh viên và người hướng dẫn xác nhận phạm vi đóng góp, tài liệu tham khảo, lý do có ghi nhận và giới hạn so sánh. |

## 4. Thứ tự phân tích chuyên sâu đến ngày 29/01/2027

Lịch dưới đây là đề xuất cho các phép đo T1–T8. Kết quả build và kiểm thử ngày 29/12 được ghi riêng trong [06](06_THESIS_READINESS.md). Các mã T trỏ tới [ma trận thực nghiệm](06_THESIS_READINESS.md).

| Mốc đề xuất | Việc ưu tiên | Đầu ra cần kiểm tra |
|---|---|---|
| 29–31/12 | Chốt Q01–Q05, Q10–Q11, Q13–Q15. Kiểm tra sớm khả năng tiếp cận phần cứng và dữ liệu hợp lệ. | Phạm vi được duyệt, sơ đồ máy thực tế, phiên bản demo, điều kiện đo và kế hoạch dự phòng. |
| 01–05/01 | Lần theo `createBorrow → processReturn → cancel`, khóa DB, DTO và thay đổi từng bảng. | Bảng quy tắc, chuỗi request đã ẩn dữ liệu, T1–T2 và các ngoại lệ. |
| 06–10/01 | Lần theo `record_offline_* → flush_pending_queue → refresh_caches_from_server`. | Sơ đồ mất phản hồi và hai kiosk, kết quả T3, hướng xử lý conflict. |
| 11–16/01 | Phân tích `CameraThread → match_face`, đăng ký và đồng bộ NPZ. Đo cả quét thẻ. | T4–T6 tách detector, định danh, độ trễ đầu cuối và khả năng đọc UID. |
| 17–21/01 | Đối chiếu Web Admin, quyền, báo cáo, cài đặt và phục hồi. | T7–T8, bảng chênh lệch, giới hạn và quy trình demo có thể lặp lại. |
| 22–28/01 | Hoàn thiện báo cáo, tập thuyết trình và diễn tập mất mạng. | Mỗi kết luận gắn với mã, phép đo hoặc xác nhận. Ghi rõ các mục chưa xác minh trên slide giới hạn. |

**Mẫu theo dõi.** Mỗi lần cập nhật nên ghi mã Q, ngày, phiên bản, vai trò xác nhận, bằng chứng đã ẩn dữ liệu, kết luận, giới hạn còn lại và mục báo cáo cần sửa. Giữ riêng kết quả đo với giả thuyết để tránh biến kế hoạch thành kết quả.
