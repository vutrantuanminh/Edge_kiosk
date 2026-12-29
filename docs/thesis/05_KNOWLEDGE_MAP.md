# Bản đồ kiến thức để đọc mã và bảo vệ

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · [01](01_SYSTEM_ARCHITECTURE.md) · [02](02_TECHNOLOGY_STACK.md) · [03](03_CODEBASE_MAP.md) · [04](04_FUNCTIONAL_INVENTORY.md) · **05** · [06](06_THESIS_READINESS.md) · [07](07_OPEN_QUESTIONS.md)

**S — Kế hoạch học dựa trên bản mã.** P0 cần tự vẽ lại luồng, chỉ đúng file và giải thích cả trường hợp lỗi. P1 cần mô tả cơ chế và giới hạn. P2 cần biết nguyên lý cùng vị trí trong dự án. P3 phục vụ câu hỏi mở rộng. Cột minh chứng chỉ tới hiện thực **X**. Câu hỏi là bài tập tự kiểm tra, không phải câu hỏi hội đồng đã đưa ra.

## 1. Kiến thức nền tảng

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | ID, UUID, khóa nghiệp vụ, Map, Set, quan hệ một–nhiều | Giải thích sự khác nhau giữa `teacherId`, `equipmentId`, `epc`, ID phiếu, `clientTxId` và `borrowRef`. Vì sao mượn gửi ID thiết bị còn trả gửi danh sách EPC? [backend/src/transactions/dto/borrow.dto.ts](../../backend/src/transactions/dto/borrow.dto.ts), [backend/src/transactions/dto/return.dto.ts](../../backend/src/transactions/dto/return.dto.ts) |
| P0 | HTTP, JSON, exception, timeout, commit | Nếu client chờ hết hạn thì có biết DB đã ghi hay chưa? Chỉ ra mã yêu cầu được giữ lại ở đâu. [borrow_equipments](../../kiosk/core/data_manager.py), [_handle_response](../../kiosk/core/api_client.py) |
| P0 | Atomicity, isolation, khóa, rollback | Vẽ hai yêu cầu mượn cùng giáo viên nhưng khác thiết bị. Xác định hàng bị khóa và điểm đọc lại. [createBorrow](../../backend/src/transactions/transactions.service.ts) |
| P1 | Thread, process, event loop, race condition | Phân biệt thread Qt, worker Python, tiến trình C và tiến trình Python do Node khởi chạy. [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py), [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts) |
| P2 | Timestamp, đồng hồ và thứ tự | So sánh `occurredAt`, `createdAt`, `completedAt` và thứ tự theo queue ID. Điều gì xảy ra khi đồng hồ kiosk sai? [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [backend/src/transactions/transaction.entity.ts](../../backend/src/transactions/transaction.entity.ts) |

## 2. Công nghệ

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | NestJS module, DI, controller, service, DTO, entity | Lần theo `POST /api/transactions/return` từ pipe đến `manager.save`. Ai kiểm tra định dạng, ai đối chiếu phiếu? [backend/src/main.ts](../../backend/src/main.ts), [backend/src/transactions/transactions.controller.ts](../../backend/src/transactions/transactions.controller.ts), [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts) |
| P0 | PyQt5 signal/slot, QObject, QThread, QTimer | Vì sao có `SyncSignalBridge` và `_face_lookup_seq`? Vẽ tình huống hủy phiên trước khi tra cứu xong. [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) |
| P1 | TypeORM, PostgreSQL, foreign key, index | Phân biệt index tra cứu trên giáo viên/trạng thái với unique index cho mã gửi lại. [backend/src/transactions/transaction.entity.ts](../../backend/src/transactions/transaction.entity.ts) |
| P1 | Linux I2C, PN532, ACK, timeout, stdout | Mô tả từ `pn532_read_passive_target` đến `trigger_tag`. Chỉ ra nơi chống quẹt lặp. [kiosk/iot/src/pn532_i2c.c](../../kiosk/iot/src/pn532_i2c.c), [kiosk/iot/src/main.c](../../kiosk/iot/src/main.c), [kiosk/iot/rfid_service.py](../../kiosk/iot/rfid_service.py) |
| P2 | DOM, fetch, Promise, canvas, Blob | Xác định phần nào tổng hợp top 5 và phần nào lưu ngưỡng quá hạn. [loadReports, renderTopTables, getOverdueHoursLimit](../../web_admin/index.html) |

## 3. Kiến trúc

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | Edge computing và ranh giới xử lý | Đánh dấu nơi có ảnh, vector, UUID và phiếu trong [sơ đồ 01](01_SYSTEM_ARCHITECTURE.md). Đăng ký qua web và nhận diện tại kiosk chạy ở đâu? [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py), [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) |
| P0 | Cache, transactional outbox, FIFO, idempotency | Vẽ hai trường hợp mất mạng trước khi gửi và sau khi server commit. Theo dõi `PENDING`, `SYNCED`, `CONFLICT` và mã gửi lại. [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py) |
| P0 | Tính nhất quán giữa nhiều máy | Vì sao khóa PostgreSQL chỉ có hiệu lực khi lệnh tới server? Nêu cách phát hiện một quyết định local bị bác. [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts), [flush_pending_queue](../../kiosk/core/data_manager.py) |
| P1 | Nhất quán DB và file | Nếu script ghi NPZ xong nhưng DB lỗi, còn gì trên đĩa? `os.replace` bảo vệ bước nào? [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py), [enrollWeb](../../backend/src/teachers/teachers.service.ts) |

## 4. Nghiệp vụ

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | Máy trạng thái của phiên, phiếu, item, thiết bị, sự cố | Phân biệt `completed` của phiếu, `missing` của item, `lost` của thiết bị và `open` của incident. [backend/src/transactions/transaction-item.entity.ts](../../backend/src/transactions/transaction-item.entity.ts), [backend/src/equipments/equipment-incident.entity.ts](../../backend/src/equipments/equipment-incident.entity.ts) |
| P0 | Điều kiện mượn, trả, hủy | Nêu cách xử lý phiếu cũ, sai tòa, thiếu thiết bị, quét thừa, trùng EPC trong cả trả và báo hỏng. [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts) |
| P1 | Quyền quản lý và lịch sử | Phân tích khi nào xóa bị từ chối, khi nào giáo viên bị khóa và khi nào incident đóng. [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts), [backend/src/equipments/equipments.service.ts](../../backend/src/equipments/equipments.service.ts) |
| P1 | Đối soát vật lý | Tích chọn bằng tay xác nhận dữ liệu nào? Còn cần ai xác nhận món đồ được hoàn trả? [_toggle_return_tick, submit_transaction](../../kiosk/ui/kiosk_app.py) |

## 5. Thuật toán

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | HOG, bounding box, resize, BGR/RGB, embedding | Vẽ đường từ frame tới vector 128D. Giải thích vì sao cần nhân lại tọa độ khi đổi từ ảnh thu nhỏ về ảnh gốc. [CameraThread.run](../../kiosk/ui/kiosk_app.py) |
| P0 | Chuẩn hóa, khoảng cách Euclid, ngưỡng và ưu tiên nhóm | Với vector có norm dương, đặt `q = x / norm(x)` và `dᵢ = norm(Mᵢ − q)`. Xác định ứng viên được chấp nhận theo nhánh thực tế. [match_face](../../kiosk/ai/face_engine.py) |
| P0 | Chi phí và đánh giá | Tự suy ra O(ND) cho matching. Phân biệt detection rate, nhận đúng danh tính, chấp nhận nhầm và từ chối nhầm. [tools/benchmark/test_accuracy.py](../../tools/benchmark/test_accuracy.py), [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) |
| P1 | Chính sách đăng ký trùng | So sánh `find_nearest` với `match_face`. Chỉ ra khác biệt ngưỡng giữa CLI, web và camera trong [02](02_TECHNOLOGY_STACK.md). |
| P2 | Nội bộ mô hình | Phân biệt phần tự viết với lời gọi thư viện. Muốn mô tả tầng mạng, landmark hoặc tăng tốc phải có thêm nguồn về phiên bản thực dùng. [kiosk/requirements.txt](../../kiosk/requirements.txt) |

## 6. Triển khai

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | Sơ đồ máy và dữ liệu | Vẽ máy chạy backend, kiosk, trình duyệt, DB, nơi nối camera và PN532. Phân biệt sơ đồ thực tế với cấu hình hỗ trợ. [scripts/start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [scripts/sync_and_run.sh](../../scripts/sync_and_run.sh) |
| P0 | Điểm kết nối | Với Web Admin mở ở cổng 8081, xác định URL API mặc định và cách đổi khi backend ở máy khác. Giải thích vì sao kiosk có thể nhận `/health` thành công nhưng Web Admin báo kiểm tra khóa khi gọi `/teachers`. [open_admin.sh](../../scripts/open_admin.sh), [main.ts](../../backend/src/main.ts), [Web Admin](../../web_admin/index.html) |
| P1 | Chọn máy chủ trên Jetson | So sánh ba trường hợp đặt URL, chỉ đặt IP hoặc để tự dò. Chỉ ra khi nào launcher chạy backend cục bộ và khi nào worker thử lại `/equipments`. [start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [config.py](../../kiosk/core/config.py), [api_client.py](../../kiosk/core/api_client.py) |
| P1 | Seed, migration và synchronize | Giải thích tác động trên DB trống và DB đã có bảng, vị trí schema và dữ liệu mẫu. [backend/src/app.module.ts](../../backend/src/app.module.ts), [backend/src/database/seed.ts](../../backend/src/database/seed.ts), [backend/src/data-source.ts](../../backend/src/data-source.ts) |
| P2 | Build native và môi trường | Giải thích vì sao Web Admin cần `--once` còn kiosk đọc liên tục. Xác định máy cần có binary và quyền I2C trong từng trường hợp. [main.c](../../kiosk/iot/src/main.c), [scanRfidHardware](../../backend/src/equipments/equipments.service.ts), [kiosk/iot/Makefile](../../kiosk/iot/Makefile), [scripts/setup_local.sh](../../scripts/setup_local.sh) |
| P3 | Tái lập bản mã | Phân biệt commit với working tree qua [00](00_PROJECT_OVERVIEW.md), chỉ ra migration khởi tạo nằm ở đâu và dữ liệu nào bị Git bỏ qua. |

## 7. Kiểm thử

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | Unit, integration, E2E, simulator, thực nghiệm | Lập bảng trường hợp nào dùng mock, có DB thật, chạy qua HTTP hoặc cần phần cứng. [backend/test/app.e2e-spec.ts](../../backend/test/app.e2e-spec.ts), [kiosk/tests/test_offline_sync.py](../../kiosk/tests/test_offline_sync.py), [kiosk/tests/run_kiosk_simulator.py](../../kiosk/tests/run_kiosk_simulator.py) |
| P0 | Kịch bản lỗi và tiêu chí đúng | Theo dõi số phiếu, item, trạng thái kho và queue sau khi gửi lại, không chỉ nhìn thông báo UI. [backend/src/transactions/transactions.service.spec.ts](../../backend/src/transactions/transactions.service.spec.ts), [kiosk/tests/test_offline_sync.py](../../kiosk/tests/test_offline_sync.py) |
| P1 | Thiết kế phép đo | Nêu tập đăng ký, tập truy vấn, người ngoài tập, mẫu số từng chỉ số, số lần lặp và cách thu p50/p95. Xem [06](06_THESIS_READINESS.md). |
| P2 | Dữ liệu thử | Phát hiện nhánh sinh vector ngẫu nhiên và so sánh với nhánh bỏ qua ảnh lỗi. [tools/benchmark/extract_celeba_db.py](../../tools/benchmark/extract_celeba_db.py), [tools/benchmark/clean_and_rebuild_real_db.py](../../tools/benchmark/clean_and_rebuild_real_db.py) |

## 8. Bảo mật và hiệu năng

| Mức | Cần nắm | Bài tự kiểm tra và căn cứ |
|---|---|---|
| P0 | Quyền truy cập và bảo vệ dữ liệu sinh trắc học | Phân biệt nhận diện, thẻ quản lý, khóa API, CORS và phân quyền. Ai tải được NPZ theo cấu hình hiện tại? [backend/src/main.ts](../../backend/src/main.ts), [backend/src/teachers/teachers.controller.ts](../../backend/src/teachers/teachers.controller.ts) |
| P1 | Dữ liệu cũ và thiết bị bị thu hồi | Trình bày giới hạn của tra cứu local khi tài khoản vừa bị khóa trên máy khác. [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py), [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) |
| P1 | Độ trễ và tài nguyên | Phân tách camera, AI, I2C, mạng, DB và render. Tìm lệnh HTTP có thể chặn Qt và khác biệt giữa giới hạn lịch sử kiosk với web. [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py), [web_admin/index.html](../../web_admin/index.html) |
| P3 | Hướng mở rộng | So sánh phân trang, đồng bộ thay đổi và truy vấn vector có chỉ mục bằng tải đo được. Đây là đề xuất nghiên cứu sau khi có baseline. |

## 9. Ba bài tự bảo vệ không cần mở máy

1. **Bài đối soát.** Mượn A, B, C. Trả A, báo hỏng B, bỏ sót C và quét thêm D đã đăng ký ngoài phiếu. Dự đoán item lần lượt `returned`, `damaged`, `missing`, `wrong`. Phiếu completed, C chuyển lost. D giữ trạng thái kho cũ. Giải thích vì sao quét riêng D sẽ bị từ chối. Căn cứ tại [processReturn](../../backend/src/transactions/transactions.service.ts).
2. **Bài mất phản hồi.** Server đã ghi phiếu nhưng kiosk mất phản hồi. Vẽ mã nào giữ nguyên khi lưu SQLite và khi replay. Sau đó xét trường hợp cache thiếu thiết bị. Căn cứ tại [borrow_equipments](../../kiosk/core/data_manager.py) và [record_offline_borrow](../../kiosk/core/offline_store.py).
3. **Bài ngưỡng.** Giả sử ứng viên thường gần nhất có d = 0,43 và demo có d = 0,20. Theo nhánh hiện tại ứng viên thường được trả trước. Đây là ví dụ tính theo điều kiện, không phải kết quả thực nghiệm. Căn cứ tại [match_face](../../kiosk/ai/face_engine.py).
