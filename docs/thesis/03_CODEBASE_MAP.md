# Bản đồ mã nguồn theo đường gọi

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · [01](01_SYSTEM_ARCHITECTURE.md) · [02](02_TECHNOLOGY_STACK.md) · **03** · [04](04_FUNCTIONAL_INVENTORY.md) · [05](05_KNOWLEDGE_MAP.md) · [06](06_THESIS_READINESS.md) · [07](07_OPEN_QUESTIONS.md)

**X** — Cột trái dẫn tới source trong working tree. Caller bao gồm framework, callback và script. **S** — P0 cần trình bày sâu, P1 cần giải thích rõ, P2 cần biết nguyên lý, P3 bổ sung. Mức này đánh giá giá trị đọc hiểu, không đo tần suất thực tế.

## 1. Đi từ thao tác đến nơi ghi dữ liệu

| Tình huống | Các symbol nên tìm theo thứ tự |
|---|---|
| Khởi động Jetson | `start_kiosk_jetson.sh` → `runtime.env` nếu có → `make` → kiểm tra khóa và I2C → backend cục bộ nếu đủ điều kiện → `kiosk/main.py` → `KioskUI.__init__` |
| Chọn API và kiểm tra kết nối | `core.config.BACKEND_URL` → `KioskAPIClient.__init__` → `KioskDataManager.__init__` và `run_sync_cycle` → `check_health` → `AppController.getHealth` |
| Quét một thẻ từ web | `scanFromPn532Hardware` → `apiFetch` → `GET /api/equipments/scan/hardware` → `EquipmentsController.scanHardware` → `EquipmentsService.scanRfidHardware` → `rfid_reader_c --once` → `onRfidScanned` |
| Đặt mặt trước camera | `CameraThread.run` → `FaceEngine.match_face` → signal `teacher_detected` → `KioskUI.on_teacher_detected` → `_lookup_worker` → `_on_teacher_lookup_done` |
| Quẹt thẻ | `pn532_read_passive_target` → `main` in UID → `_c_binary_loop` → `trigger_tag` → `RFIDThread.on_tag` → `on_rfid_scanned` |
| Xác nhận mượn | `submit_transaction` → `_tx_worker` → `KioskDataManager.borrow_equipments` → `KioskAPIClient.borrow_equipments` → `TransactionsController.borrow` → `TransactionsService.createBorrow` |
| Trả thiếu | `_toggle_return_tick` hoặc quét → `_open_incident_popup` nếu có sự cố → `submit_transaction` → `KioskDataManager.return_equipments` → `KioskAPIClient.return_equipments` → `TransactionsController.processReturn` → `TransactionsService.processReturn` → `_on_tx_finished` |
| Mất mạng | `should_use_local_store` hoặc `NetworkConnectionError` → `record_offline_*` → `run_sync_cycle` → `flush_pending_queue` → `replay_request` → `mark_*` |
| Đăng ký qua web | `captureAndEnroll` → `TeachersController.enrollWeb` → `TeachersService.enrollWeb` → `process_enrollment` → `add_or_update_teacher` → lưu hồ sơ |
| Xem báo cáo | `switchTab` → `loadReports` → `loadEquipments`, `loadTransactions`, `loadIncidents` → `renderReportsKpis` và `renderTopTables` |

Các mũi tên rút gọn ranh giới HTTP, Qt signal và subprocess. Xem [01](01_SYSTEM_ARCHITECTURE.md) để phân biệt luồng đồng bộ và bất đồng bộ.

## 2. Kiosk và phần cứng

| File chính | Caller → trách nhiệm → callee | Ưu tiên |
|---|---|---|
| [kiosk/main.py](../../kiosk/main.py) | Lệnh Python hoặc launcher → thiết lập đường dẫn import → `ui.kiosk_app.main` tạo `QApplication` và `KioskUI` | P1 |
| [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) | `main` hoặc simulator → `KioskUI.initUI`, `ManagerTable`, `KioskState`, `SyncSignalBridge`, `CameraThread`, `RFIDThread` → engine, service, manager, timer. Đọc từ `__init__` rồi đến handler, có thể bỏ qua style lượt đầu. | P0 |
| [kiosk/core/config.py](../../kiosk/core/config.py) | UI, client, driver và AI import → `detect_backend_ip`, `get_jetson_csi_pipeline`, đường dẫn và hằng → biến môi trường, kiểm tra nền tảng | P1 |
| [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py) | UI và worker → `KioskDataManager` chọn online/local, quản lý trạng thái kết nối → `KioskAPIClient`, `OfflineStore`, listener | P0 |
| [kiosk/core/api_client.py](../../kiosk/core/api_client.py) | Manager, FaceEngine và bài live → `KioskAPIClient._handle_response`, `replay_request`, phương thức theo tài nguyên → requests, API và file tải về | P0 |
| [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py) | Manager, UI đọc cache thẻ → `OfflineStore._init_db`, `record_offline_*`, `get_pending_items`, `mark_*`, `replace_*` → sqlite3, JSON | P0 |
| [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) | Camera, CLI, script AI → `FaceEngine.load_known_teachers`, `sync_with_backend`, `match_face`, `find_nearest`, `_save_to_npz` → NumPy, filesystem, API | P0 |
| [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py) | `TeachersService.enrollWeb` → `main` và `process_enrollment` → OpenCV, face_recognition, FaceEngine, JSON qua stdout | P0 |
| [kiosk/ai/remove_teacher_embedding.py](../../kiosk/ai/remove_teacher_embedding.py) | `TeachersService.cleanupTeacherFiles` → `main` → `FaceEngine.remove_teacher`, lưu cache AI | P1 |
| [kiosk/iot/rfid_service.py](../../kiosk/iot/rfid_service.py) | `RFIDThread` → `RFIDService._init_hardware`, `start`, `_c_binary_loop` hoặc `_python_loop` → subprocess C hoặc PN532 Python, callback | P0 |
| [kiosk/iot/src/main.c](../../kiosk/iot/src/main.c) | RFIDService, CLI, backend hoặc người chạy binary → `main`, `sigint_handler` → cấu hình SAM, vòng đọc, lọc lặp, stdout. Cờ `--once` dừng sau UID đầu tiên | P0 |
| [kiosk/iot/src/pn532_i2c.c](../../kiosk/iot/src/pn532_i2c.c), [kiosk/iot/include/pn532_i2c.h](../../kiosk/iot/include/pn532_i2c.h) | `main` → `pn532_init`, `pn532_get_firmware_version`, `pn532_sam_config`, `pn532_read_passive_target` → frame lệnh, chờ ACK và phản hồi I2C | P1 |
| [kiosk/iot/Makefile](../../kiosk/iot/Makefile) | Launcher Jetson, setup hoặc `_ensure_c_binary` → biên dịch và liên kết → `bin/rfid_reader_c` | P2 |
| [kiosk/data/](../../kiosk/data/), [.gitignore](../../.gitignore) | OfflineStore và FaceEngine → vùng runtime cho SQLite, vector, ảnh và metadata. Git giữ marker thư mục giáo viên. | P1 |

**Mốc trong file UI lớn.** Đọc theo cụm `on_teacher_detected`, `on_rfid_scanned`, `refresh_unified_view`, `_rebuild_return_list`, `submit_transaction`, `_on_tx_finished`. Sau đó xem `_enter_manager_mode`, `load_equipment_list`, `_manager_hall_rows`, `_filter_equipment_list`, `save_new_equipment`, `save_edit_equipment`, `delete_selected_equipment`, `load_manager_history`, `_filter_history`, `load_manager_incidents`, `_filter_incidents` và `reset_to_ready`. Mỗi cụm có thể được tìm bằng tên hàm trong [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py).

**Hai nhịp kiểm tra.** `KioskUI.check_backend_connection` chạy theo timer 5 giây, đọc trạng thái từ manager và có thể kiểm tra cập nhật kho khuôn mặt. `KioskDataManager.run_sync_cycle` gọi `check_health` trong worker, mặc định chờ 4 giây giữa các chu kỳ. [KioskUI](../../kiosk/ui/kiosk_app.py), [KioskDataManager](../../kiosk/core/data_manager.py).

## 3. Backend

Trong `backend/src/<module>/`, `*.module.ts` nối provider và controller qua NestJS, `dto/` khai báo đầu vào, `*.entity.ts` ánh xạ bảng, `*.service.ts` thực hiện quy tắc. Một số module không có đủ các loại file này. **X** — `TransactionsService` lấy repository qua transaction manager cho nhiều entity, không gọi trực tiếp `EquipmentsService.changeStatus` để mượn/trả.

| Đường dẫn | Caller → symbol chính → đầu ra | Ưu tiên |
|---|---|---|
| [backend/src/main.ts](../../backend/src/main.ts), [backend/src/app.module.ts](../../backend/src/app.module.ts), [backend/src/app.controller.ts](../../backend/src/app.controller.ts) | Node → `bootstrap`, `AppModule` và `AppController.getHealth` → middleware, pipe, CORS, module và kết nối DB | P0 |
| [backend/src/transactions/transactions.controller.ts](../../backend/src/transactions/transactions.controller.ts), [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts) | Kiosk, web → `TransactionsController` và `TransactionsService`, `findAllActive`, `findActiveByTeacher`, `createBorrow`, `processReturn`, `cancel` → TypeORM manager | P0 |
| [backend/src/transactions/dto/](../../backend/src/transactions/dto/), [backend/src/transactions/transaction.entity.ts](../../backend/src/transactions/transaction.entity.ts), [backend/src/transactions/transaction-item.entity.ts](../../backend/src/transactions/transaction-item.entity.ts) | Controller và ORM → `BorrowDto`, `ReturnDto`, `ReturnIncidentDto`, `Transaction`, `TransactionItem` → khóa ngoại, enum, unique index | P0 |
| [backend/src/equipments/equipments.controller.ts](../../backend/src/equipments/equipments.controller.ts), [backend/src/equipments/equipments.service.ts](../../backend/src/equipments/equipments.service.ts) | Web, kiosk, CLI → `EquipmentsController`, `EquipmentsService.findByEpc`, `create`, `update`, `remove`, `findAllIncidents`, `scanRfidHardware` → repository, tiến trình C | P0 |
| [backend/src/equipments/equipment.entity.ts](../../backend/src/equipments/equipment.entity.ts), [backend/src/equipments/equipment-incident.entity.ts](../../backend/src/equipments/equipment-incident.entity.ts), [backend/src/equipments/dto/](../../backend/src/equipments/dto/) | Service kho và giao dịch → `Equipment`, `EquipmentIncident`, `EquipmentStatus`, `IncidentType`, `IncidentStatus` → trạng thái hiện thời và lịch sử | P0 |
| [backend/src/teachers/teachers.controller.ts](../../backend/src/teachers/teachers.controller.ts), [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts), [backend/src/teachers/teacher.entity.ts](../../backend/src/teachers/teacher.entity.ts), [backend/src/teachers/dto/](../../backend/src/teachers/dto/) | Kiosk, web, CLI → `TeachersController`, `TeachersService.findByEmployeeCode`, `enrollWeb`, `remove`, `setStatus`, `getFaceDbPath` → `Teacher`, `Transaction`, file, script Python | P0 |
| [backend/src/managers/managers.controller.ts](../../backend/src/managers/managers.controller.ts), [backend/src/managers/managers.service.ts](../../backend/src/managers/managers.service.ts), [backend/src/managers/manager.entity.ts](../../backend/src/managers/manager.entity.ts) | Kiosk và công cụ thẻ → `ManagersController`, `ManagersService.findByRfid`, `create`, `update` → `Manager`, `LectureHall` | P1 |
| [backend/src/lecture-halls/lecture-halls.controller.ts](../../backend/src/lecture-halls/lecture-halls.controller.ts), [backend/src/lecture-halls/lecture-halls.service.ts](../../backend/src/lecture-halls/lecture-halls.service.ts), [backend/src/lecture-halls/lecture-hall.entity.ts](../../backend/src/lecture-halls/lecture-hall.entity.ts) | Kiosk, web, công cụ → `LectureHallsController`, `LectureHallsService.findByCode`, `findAll` → `LectureHall` cùng managers và equipments | P1 |
| [backend/src/admins/admins.controller.ts](../../backend/src/admins/admins.controller.ts), [backend/src/admins/admins.service.ts](../../backend/src/admins/admins.service.ts) | Route HTTP → `AdminsController`, `AdminsService` → repository `Admin`. Chưa thấy tab web tương ứng. | P2 |
| [backend/src/super-managers/super-managers.controller.ts](../../backend/src/super-managers/super-managers.controller.ts), [backend/src/super-managers/super-managers.service.ts](../../backend/src/super-managers/super-managers.service.ts) | Route HTTP → `SuperManagersController`, `SuperManagersService.findByUsername` và CRUD → `SuperManager` | P2 |
| [backend/src/config/database.config.ts](../../backend/src/config/database.config.ts), [backend/src/data-source.ts](../../backend/src/data-source.ts) | AppModule hoặc TypeORM CLI → config `database` hoặc `AppDataSource` → PostgreSQL | P1 |
| [backend/src/database/seed.ts](../../backend/src/database/seed.ts), [backend/src/database/migrations/1798416000000-InitialSchema.ts](../../backend/src/database/migrations/1798416000000-InitialSchema.ts) | Script npm → `seed` hoặc `InitialSchema1798416000000.up/down` → dữ liệu mẫu hoặc DDL | P1 |

### Tra cứu module và hợp đồng đầu vào

Đọc từ [AppModule](../../backend/src/app.module.ts) đến module tương ứng, sau đó đối chiếu tham số controller với DTO và service. Các liên kết sau ghi tên class để tra cứu. Quy tắc phụ thuộc trạng thái kho, lịch sử hoặc quan hệ giữa các bản ghi cần đọc tiếp ở service.

| Module | DTO hoặc entity cần mở | Điểm phân biệt |
|---|---|---|
| [transactions](../../backend/src/transactions/transactions.module.ts) | [BorrowDto](../../backend/src/transactions/dto/borrow.dto.ts), [ReturnDto](../../backend/src/transactions/dto/return.dto.ts), [Transaction](../../backend/src/transactions/transaction.entity.ts) | Mượn nhận danh sách ID thiết bị. Trả nhận EPC và có thể kèm `ReturnIncidentDto`. |
| [equipments](../../backend/src/equipments/equipments.module.ts) | [CreateEquipmentDto](../../backend/src/equipments/dto/create-equipment.dto.ts), [QueryEquipmentDto](../../backend/src/equipments/dto/query-equipment.dto.ts), [UpdateEquipmentDto](../../backend/src/equipments/dto/update-equipment.dto.ts), [Equipment](../../backend/src/equipments/equipment.entity.ts) | Tạo cho phép chỉ định ID. Cập nhật thêm trạng thái và thông tin báo sự cố. |
| [teachers](../../backend/src/teachers/teachers.module.ts) | [CreateTeacherDto](../../backend/src/teachers/dto/create-teacher.dto.ts), [EnrollTeacherWebDto](../../backend/src/teachers/dto/enroll-teacher-web.dto.ts), [QueryTeacherDto](../../backend/src/teachers/dto/query-teacher.dto.ts), [UpdateTeacherDto](../../backend/src/teachers/dto/update-teacher.dto.ts), [Teacher](../../backend/src/teachers/teacher.entity.ts) | Đăng ký ảnh tách khỏi tạo hồ sơ. File update còn chứa `UpdateTeacherStatusDto` và `UpdateEmbeddingPathDto`. |
| [lecture-halls](../../backend/src/lecture-halls/lecture-halls.module.ts) | [CreateLectureHallDto](../../backend/src/lecture-halls/dto/create-lecture-hall.dto.ts), [UpdateLectureHallDto](../../backend/src/lecture-halls/dto/update-lecture-hall.dto.ts), [LectureHall](../../backend/src/lecture-halls/lecture-hall.entity.ts) | Mã tòa, tên và vị trí là các thuộc tính danh mục. |
| [managers](../../backend/src/managers/managers.module.ts) | [CreateManagerDto](../../backend/src/managers/dto/create-manager.dto.ts), [UpdateManagerDto](../../backend/src/managers/dto/update-manager.dto.ts), [Manager](../../backend/src/managers/manager.entity.ts) | Mã cán bộ, tòa, thẻ và trạng thái phục vụ tra cứu quản lý. |
| [admins](../../backend/src/admins/admins.module.ts) | [CreateAdminDto](../../backend/src/admins/dto/create-admin.dto.ts), [UpdateAdminDto](../../backend/src/admins/dto/update-admin.dto.ts), [Admin](../../backend/src/admins/admin.entity.ts) | Trường username có ở DTO tạo, không có ở DTO cập nhật. |
| [super-managers](../../backend/src/super-managers/super-managers.module.ts) | [CreateSuperManagerDto](../../backend/src/super-managers/dto/create-super-manager.dto.ts), [UpdateSuperManagerDto](../../backend/src/super-managers/dto/update-super-manager.dto.ts), [SuperManager](../../backend/src/super-managers/super-manager.entity.ts) | Hồ sơ có trường xác thực tùy chọn. Cần kiểm tra dữ liệu trả về ở [06](06_THESIS_READINESS.md). |

## 4. Web Admin theo vùng trong một file

Mọi hàng ở đây thuộc [web_admin/index.html](../../web_admin/index.html). Caller gồm `window.onload`, DOM event và các handler nằm trong template HTML.

| Vùng | Symbol → dependency hoặc đích | Ưu tiên |
|---|---|---|
| Kết nối và tab | `getApiUrl`, `apiFetch`, `checkHealth`, `connectAdmin`, `switchTab` → `GET /api/teachers`, bốn tab | P1 |
| Giảng viên | `loadTeachers`, `filterTeachers`, `handleToggleTeacherStatus`, `handleDeleteTeacher` → API teachers | P1 |
| Ảnh | `setupPhotoDropzone`, `startWebcam`, `takeSnapshot`, `captureAndEnroll` → FileReader, canvas, API enroll-web | P0 |
| Kho | `loadLectureHallsForSelect`, `filterEquipments`, `scanFromPn532Hardware`, `onRfidScanned`, `submitEquipmentEnroll`, `saveEditEquipment`, `handleDeleteEquipment` → API kho và tòa | P1 |
| Phiếu | `loadTransactions`, `isTransactionOverdue`, `toggleAutoRefreshTx`, `handleCancelTransaction` → cache JS, timer, localStorage và API | P0 |
| Báo cáo | `loadReports`, `renderReportsKpis`, `renderTopTables`, `filterIncidents`, `resolveIncidentFromWeb`, `exportCsv` → cache, API, tải file | P1 |

## 5. Lối chạy riêng, công cụ và kiểm thử

| Đường dẫn | Caller → hành động → đích | Ưu tiên |
|---|---|---|
| [scripts/setup_local.sh](../../scripts/setup_local.sh), [scripts/start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [scripts/sync_and_run.sh](../../scripts/sync_and_run.sh), [scripts/open_admin.sh](../../scripts/open_admin.sh) | Người vận hành → cài đặt, launcher Jetson, SSH/rsync hoặc trình duyệt → backend, kiosk, web qua HTTP cổng 8081 | P1 |
| [scripts/manage_teachers.sh](../../scripts/manage_teachers.sh), [kiosk/cli/scan_face_teacher.py](../../kiosk/cli/scan_face_teacher.py) | Menu/lệnh shell → `scan_and_enroll` → camera, FaceEngine, REST do shell gọi | P1 |
| [scripts/manage_equipments.sh](../../scripts/manage_equipments.sh), [kiosk/cli/scan_rfid_equipment.py](../../kiosk/cli/scan_rfid_equipment.py) | Menu/lệnh shell → `interactive_rfid_scan`, `check_epc_exists` → binary, nhập tay, REST | P1 |
| [scripts/set_master_key.sh](../../scripts/set_master_key.sh), [tools/admin/set_master_key.py](../../tools/admin/set_master_key.py) | CLI → `list_keys`, `set_key`, `clear_key` → API cán bộ và tòa | P1 |
| [scripts/scan_master_key.sh](../../scripts/scan_master_key.sh), [tools/admin/scan_master_key.py](../../tools/admin/scan_master_key.py) | CLI tại máy hoặc SSH → `ensure_lecture_hall`, `scan_single_card`, `assign_master_key_to_hall` → C và REST | P1 |
| [kiosk/tests/run_kiosk_simulator.py](../../kiosk/tests/run_kiosk_simulator.py) | `main` → `SimulatorBackend`, `SimulatorControlPanel` → KioskUI, store tạm | P1 |
| [kiosk/tests/test_offline_sync.py](../../kiosk/tests/test_offline_sync.py) | unittest → `TestOfflineSyncArchitecture`, `MockAPIClient` hoặc `run_live_backend_e2e_test` → SQLite và tùy chọn HTTP | P0 |
| [kiosk/tests/test_camera.py](../../kiosk/tests/test_camera.py), [kiosk/tests/test_celeba_match.py](../../kiosk/tests/test_celeba_match.py) | Chạy riêng → `test_camera` hoặc `main` → OpenCV và thử matching | P2 |
| [backend/src/app.controller.spec.ts](../../backend/src/app.controller.spec.ts), [backend/src/teachers/teachers.service.spec.ts](../../backend/src/teachers/teachers.service.spec.ts), [backend/src/equipments/equipments.service.spec.ts](../../backend/src/equipments/equipments.service.spec.ts), [backend/src/transactions/transactions.service.spec.ts](../../backend/src/transactions/transactions.service.spec.ts), [backend/test/app.e2e-spec.ts](../../backend/test/app.e2e-spec.ts) | Vitest → controller/service với mock hoặc Nest app và Supertest → assertion và DB cho E2E | P0 |
| [tools/benchmark/download_lfw.py](../../tools/benchmark/download_lfw.py), [tools/benchmark/download_celeba.py](../../tools/benchmark/download_celeba.py), [tools/benchmark/test_accuracy.py](../../tools/benchmark/test_accuracy.py) | Chạy riêng → `download_images`, `download_celeba`, `run_test` → bộ ảnh và báo cáo detector | P1 |
| [tools/benchmark/extract_celeba_db.py](../../tools/benchmark/extract_celeba_db.py), [tools/benchmark/clean_and_rebuild_real_db.py](../../tools/benchmark/clean_and_rebuild_real_db.py) | Chạy riêng → `process_single_image`, `main` → NPZ, SQL qua Docker hoặc đọc API | P2 |

Các file `__init__.py` thuộc cấu trúc package. File lock, cấu hình TypeScript, Vitest, lint, định dạng và Pyright phục vụ công cụ. Mức ưu tiên của phần thiết lập chi tiết là P3, trừ khi cần tái lập môi trường.
