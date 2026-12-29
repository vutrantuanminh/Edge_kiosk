# Kiểm kê chức năng và REST API

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · [01](01_SYSTEM_ARCHITECTURE.md) · [02](02_TECHNOLOGY_STACK.md) · [03](03_CODEBASE_MAP.md) · **04** · [05](05_KNOWLEDGE_MAP.md) · [06](06_THESIS_READINESS.md) · [07](07_OPEN_QUESTIONS.md)

**X** — Mỗi dòng gom một tác vụ người dùng hoặc khả năng kỹ thuật với mục đích, symbol chính, thành phần phụ thuộc và giới hạn. Cuối tài liệu có bảng **56 route** trích từ decorator đứng đầu dòng của 8 controller, gắn với handler và prefix trong [backend/src/main.ts](../../backend/src/main.ts). Không tính route minh họa trong comment. Một chức năng có thể dùng nhiều route và ngược lại.

| Ký hiệu trạng thái | Cách đọc |
|---|---|
| UI | Có đường gọi từ cửa sổ kiosk hoặc giao diện web. |
| Nền | Có lời gọi từ worker, khởi động hoặc service phục vụ luồng chính. |
| API | Có controller và handler. Mức sử dụng thực tế bên ngoài repository chưa rõ. |
| Lệnh | Cần gọi script, CLI hoặc npm riêng. |
| Thử | Test, simulator, demo, công cụ sinh dữ liệu hoặc benchmark. |
| Rời | Có khai báo nhưng chưa tìm thấy caller trong luồng chính. Chưa đủ căn cứ kết luận mã cũ hoặc có thể xóa. |

Mức **0–3** tương ứng P0–P3, là đánh giá **S** từ ảnh hưởng đến mượn/trả và khả năng bảo vệ. Cột cuối ghi điều kiện quan sát được và phần **C** cần kiểm tra. Các đường dẫn ở đầu mỗi bảng áp dụng cho toàn bộ hàng trong bảng.

## A. Nhận diện, tương tác và điều phối kiosk

Nguồn chính gồm [kiosk/main.py](../../kiosk/main.py), [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py), [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py), [kiosk/core/config.py](../../kiosk/core/config.py), [kiosk/iot/rfid_service.py](../../kiosk/iot/rfid_service.py), [kiosk/iot/src/main.c](../../kiosk/iot/src/main.c), [kiosk/iot/src/pn532_i2c.c](../../kiosk/iot/src/pn532_i2c.c).

| ID và chức năng | Trạng thái · mức | Module, symbol và dependency | Giới hạn / chưa xác minh |
|---|---|---|---|
| A01 Khởi tạo phiên và xác định tòa | Nền · 0 | `KioskUI.__init__`, `resolve_hall_info`, Qt và DataManager | Kiosk yêu cầu ID tòa khi mượn. API có thể suy ra từ thiết bị đầu tiên. |
| A02 Xem camera và phát hiện mặt | UI · 0 | `CameraThread.run`, OpenCV, HOG, Qt signal | Khung hiển thị 480 × 360. Khi đọc frame thất bại, dùng ảnh `CAMERA STANDBY`. Chưa thử CSI/USB thật. |
| A03 Trích và nhận diện | Nền · 0 | `face_encodings`, `FaceEngine.match_face`, NumPy | Ưu tiên nhóm ngoài demo, chọn mặt lớn nhất. Chưa đo sai số. |
| A04 Tải, tái tạo và cập nhật kho vector | Nền · 0 | `load_known_teachers`, `rebuild_database`, `sync_with_backend`, `check_and_reload_if_updated`, API và NPZ | Cần thử xóa, khóa, mở lại và thay đổi đồng thời. |
| A05 Quét lại mặt khi timeout, giữ danh sách thẻ | UI · 1 | `on_face_scan_failed`, `retry_face_only`, Qt | Cần thử đổi người giữa phiên. |
| A06 Đọc UID qua PN532 | Nền · 0 | `RFIDService.start`, `_c_binary_loop`, `pn532_read_passive_target`, I2C, stdout | Phụ thuộc binary, quyền cổng và trạng thái đầu đọc. |
| A07 Driver thay thế, lọc quẹt lặp | Nền · 1 | `_python_loop`, `_debounce_check`, `trigger_tag`, CircuitPython hoặc sự kiện giả lập | Thiếu hardware có nhánh simulation. Chưa đo tỷ lệ quẹt trùng. |
| A08 Nhận thẻ trước/sau mặt, bỏ món cuối và xóa phiên | UI · 0 | `on_rfid_scanned`, `_reconcile_buffered_equipments_for_borrow`, `remove_last_equipment`, `reset_to_ready` | Cần thử thẻ lạ, thẻ lặp, sai tòa. |
| A09 Kiểm tra giáo viên và tự chọn mượn/trả | UI · 0 | `on_teacher_detected`, `_on_teacher_lookup_done`, tra mã và phiếu active | Dữ liệu offline phụ thuộc lần cập nhật gần nhất. |
| A10 Đổi chế độ khi offline chưa rõ phiếu | UI · 0 | `toggle_offline_mode`, `refresh_unified_view`, cache | Không bảo đảm phiếu tồn tại trên server. |
| A11 Tích trả, bỏ tích và báo sự cố từng món | UI · 0 | `_rebuild_return_list`, `_toggle_return_tick`, `_open_incident_popup`, Qt | Có thể tích bằng tay. Chưa xác minh quy trình kiểm đếm vật lý. |
| A12 Cảnh báo trả thiếu và gửi xác nhận | UI · 0 | `submit_transaction`, QMessageBox, `_tx_worker`, DataManager | Phiếu đóng sau khi trả thành công, kể cả thiếu. |
| A13 Hiển thị kết quả và hết hạn phiên | UI · 1 | `_on_tx_finished`, `_show_result_screen`, `on_session_timeout`, QTimer | Kết quả offline cần đối chiếu sau replay. |
| A14 Vào chế độ quản lý theo thẻ | UI · 0 | `_enter_manager_mode`, `get_manager_by_rfid`, cache/API | Tài khoản phải active và mã tòa phù hợp. Cần thử thu hồi thẻ khi mất mạng. |
| A15 Duyệt kho, lọc, sắp xếp và định vị bằng thẻ | UI · 1 | `load_equipment_list`, `on_rfid_scanned`, QTableWidget | Thiếu hall ID thì trả danh sách rỗng. Tra thẻ trong các dòng đang hiển thị sau lọc. |
| A16 Thêm thiết bị, gợi ý tên, gắn thẻ và phòng | UI · 1 | `_update_add_name_preview`, `save_new_equipment`, DataManager | Cần xác nhận xử lý tên và mã bị trùng khi nhiều máy cùng tạo. |
| A17 Sửa và xóa thiết bị | UI · 1 | `save_edit_equipment`, `delete_selected_equipment`, SQLite/HTTP | Có thể bị từ chối lúc đồng bộ vì server có lịch sử. |
| A18 Xem, tìm và sắp xếp lịch sử tòa | UI · 1 | `load_manager_history`, `get_transactions`, `_filter_history` | Lọc tòa sau khi lấy tối đa 100 giao dịch toàn hệ thống. |
| A19 Lọc, sắp xếp và khắc phục sự cố | UI · 1 | `load_manager_incidents`, `_filter_incidents`, `resolve_selected_incident` → update | Danh sách kiosk dựa trên trạng thái damaged/lost hiện tại. Web đọc bảng incident. |

## B. Backend và nghiệp vụ dùng chung

Nguồn gồm [backend/src/main.ts](../../backend/src/main.ts), [backend/src/app.controller.ts](../../backend/src/app.controller.ts), [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts), [backend/src/managers/managers.service.ts](../../backend/src/managers/managers.service.ts), [backend/src/lecture-halls/lecture-halls.service.ts](../../backend/src/lecture-halls/lecture-halls.service.ts), [backend/src/admins/admins.service.ts](../../backend/src/admins/admins.service.ts), [backend/src/super-managers/super-managers.service.ts](../../backend/src/super-managers/super-managers.service.ts), [backend/src/equipments/equipments.service.ts](../../backend/src/equipments/equipments.service.ts), [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts). Các DTO, entity và controller theo module có trong [03](03_CODEBASE_MAP.md).

| ID và chức năng | Trạng thái · mức | Symbol và dependency | Giới hạn / chưa xác minh |
|---|---|---|---|
| B01 Health check | API + Nền · 1 | `AppController.getHealth`, thời gian hệ thống | Không truy vấn DB trong handler. |
| B02 Kiểm tra đầu vào và khóa dùng chung | Nền · 0 | `bootstrap`, Express, ValidationPipe, CORS | Khóa tùy chọn. Chưa thấy RBAC từng route. PUT có route nhưng thiếu trong danh sách CORS methods. |
| B03 Tra giảng đường và quản lý danh mục tòa | API + UI + Lệnh · 1 | `LectureHallsService.findByCode/findAll/create/update/remove`, TypeORM | Web dùng để chọn và lọc. Chưa thấy màn CRUD riêng. |
| B04 Hồ sơ cán bộ và thẻ quản lý | API + UI + Lệnh · 1 | `ManagersService.findByRfid/findByCode/create/update/remove`, LectureHall | Có unique trong bảng. Chưa thấy ràng buộc chéo với EPC kho. |
| B05 CRUD Admin | API · 2 | `AdminsService`, Admin repository | Chưa thấy client đăng nhập bằng bản ghi này. |
| B06 CRUD SuperManager và tra theo username | API · 2 | `SuperManagersService`, SuperManager repository | Chưa thấy luồng cấp quyền web theo hồ sơ này. Rủi ro dữ liệu xác thực được tách riêng ở [06](06_THESIS_READINESS.md). |
| B07 Tra cứu giáo viên, trạng thái, role, tìm kiếm và phiếu đang mở | API + UI · 0 | `TeachersService.findAll/findByEmployeeCode/findById`, query builder | Kiểm tra chi phí join khi danh sách lớn. |
| B08 Tạo, sửa hồ sơ và đường dẫn embedding | API + Lệnh · 1 | `create/update/updateEmbeddingPath`, Teacher repository | Đổi mã và file AI cần đối chiếu. PUT dùng chung logic update với PATCH. |
| B09 Khóa, mở và xóa có điều kiện | API + UI · 0 | `setStatus/checkCanDeactivate/remove`, Transaction repository và [kiosk/ai/remove_teacher_embedding.py](../../kiosk/ai/remove_teacher_embedding.py) | Chặn khi còn phiếu active. Có lịch sử thì khóa. Không có lịch sử thì xóa và gọi dọn file. Xử lý file có thể lỗi riêng. |
| B10 Thống kê giáo viên và lấy ảnh | API · 2 | `getTeacherStats/getPhotoPath`, DB, filesystem | Thống kê tổng và active. Chưa xác nhận caller UI xem ảnh. |
| B11 Enroll ảnh từ web | UI + API · 0 | `enrollWeb` → [process_enrollment](../../kiosk/ai/enroll_from_image.py) → FaceEngine | Từ chối ảnh quá tối, nhiều mặt hoặc thiếu mặt, mặt nhỏ và trùng theo ngưỡng. Ghi file và DB tách bước. |
| B12 Cấp metadata và tải NPZ | API + Nền · 0 | `getFaceDbInfo/downloadFaceDb`, filesystem và requests | Kiểm tra quyền tải và toàn vẹn file trên máy thật. |
| B13 Tra thiết bị theo ID, EPC, loại, trạng thái, tìm kiếm | API + UI · 0 | `EquipmentsService.findAll/findById/findByEpc`, PostgreSQL | Chưa xác minh dữ liệu mã thẻ cũ khác cách chuẩn hóa. |
| B14 Tạo thiết bị và chống trùng | API + UI · 0 | `create`, UUID do client cung cấp hoặc DB sinh, EPC và tòa | Có nhánh chọn tòa đầu theo code khi thiếu hall ID. |
| B15 Đổi thông tin, trạng thái, bảo trì và xóa | API + UI · 0 | `update/remove`, khóa hàng, TransactionItem và EquipmentIncident | Chặn đổi trạng thái mượn thủ công, chặn xóa khi đang mượn hoặc có lịch sử. |
| B16 Ghi và truy vấn sự cố chung hoặc từng thiết bị | API + UI · 0 | `findAllIncidents/findIncidentsByEquipment/update`, `processReturn` | Quản lý có thể tạo sự cố ngoài phiếu. Chuyển về available đóng các sự cố mở cùng thiết bị. |
| B17 Quét PN532 từ web | API + UI · 1 | `scanHardware` → `scanRfidHardware`, execFile, binary C | Backend gọi `--once` trên máy chủ, chờ tối đa 15 giây. Cần thử khi cùng dùng đầu đọc, xem [06](06_THESIS_READINESS.md). |
| B18 Tra phiếu theo ID, toàn bộ, active, active theo giáo viên | API + UI · 0 | `TransactionsService.findById/findAll/findAllActive/findActiveByTeacher` | `limit` tùy chọn 1–1000 với danh sách chung. Chưa thấy phân trang theo cursor. |
| B19 Mượn đồng thời và chống gửi lặp | API + UI · 0 | `createBorrow`, BorrowDto, Teacher, Equipment, Transaction và TransactionItem | Khóa giáo viên, thiết bị, kiểm tra tòa và active. Cần phân biệt kiểm tra service với unique index của mã gửi. |
| B20 Trả, đối soát, báo mất/hỏng, trả thiếu và quét nhầm | API + UI · 0 | `processReturn`, ReturnDto, Map/Set, DB transaction | `borrowRef` và tòa có thể vắng. Chi tiết từng item tại [01](01_SYSTEM_ARCHITECTURE.md). |
| B21 Hủy phiếu và trả lại trạng thái kho | API + UI · 0 | `cancel`, transaction manager | Chỉ phiếu active. Chưa thấy trường lý do và người hủy trong handler. |

## C. Lưu trữ tại biên và đồng bộ

Nguồn tại [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py), [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [kiosk/core/api_client.py](../../kiosk/core/api_client.py), [kiosk/core/config.py](../../kiosk/core/config.py), [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py).

| ID và chức năng | Trạng thái · mức | Symbol và dependency | Giới hạn / chưa xác minh |
|---|---|---|---|
| C01 Phát hiện máy chủ và tình trạng mạng | Nền · 1 | `detect_backend_ip`, `check_health`, `try_rediscover_backend` | Dò TCP cổng 3002 khi cần. Dò lại qua `/equipments` chỉ khi thiếu URL và IP cố định. |
| C02 Khởi tạo SQLite và cache tra cứu | Nền · 0 | `_connect/_init_db`, `replace_*`, `get_*`, WAL | Cache rỗng ở lần khởi động đầu cần thử. |
| C03 Chọn local và hiển thị trạng thái | UI + Nền · 0 | `should_use_local_store`, `get_status_snapshot`, `update_status_badge` | Còn pending cũng dẫn đến dùng local. |
| C04 Ghi mượn offline | Nền · 0 | `record_offline_borrow` → cache kho, phiếu, lịch sử, queue | Không giữ được khóa chung giữa các kiosk offline. |
| C05 Ghi trả offline | Nền · 0 | `record_offline_return` → cache, sự cố trong payload, queue | Khi thiếu phiếu cache có nhánh ghi tạm, thiếu đối soát đầy đủ. |
| C06 Thêm, sửa và xóa kho offline | Nền · 1 | `record_offline_create_equipment`, `record_offline_update_equipment`, `record_offline_delete_equipment` | Cần thử thao tác nối tiếp trên cùng UUID và lỗi replay giữa chừng. |
| C07 FIFO, thử lại và phân loại lỗi | Nền · 0 | `run_sync_cycle`, `flush_pending_queue`, `replay_request`, `mark_*` | Conflict tách khỏi tập pending. Chưa thấy màn xử lý từng conflict. |
| C08 Làm mới cache và dọn lệnh cũ | Nền · 1 | `refresh_caches_from_server`, `prune_synced`, API và SQLite | Nhiều HTTP request riêng, chưa có snapshot chung cho các bảng. |

## D. Web Admin

Nguồn tại [web_admin/index.html](../../web_admin/index.html). Tất cả handler dưới đây dùng JavaScript trong trình duyệt và API tương ứng ở bảng B.

| ID và mục đích | Trạng thái · mức | Symbol và dependency | Giới hạn / chưa xác minh |
|---|---|---|---|
| D01 Cấu hình URL, nhập khóa, kiểm tra và chuyển tab | UI · 1 | `apiFetch/connectAdmin/checkHealth/switchTab`, fetch | Web kiểm tra `/teachers`, báo kiểm tra khóa khi gặp 401. Kiosk dùng `/health`. |
| D02 Danh sách, lọc, sắp xếp giáo viên và xem đang mượn | UI · 1 | `renderTeachers/filterTeachers`, B07 | Dựa trên dữ liệu của lần tải gần nhất. |
| D03 Thêm giảng viên qua upload, kéo thả, webcam, chụp lại | UI · 0 | `setupPhotoDropzone/startWebcam/captureAndEnroll`, B11 | Cần kiểm tra quyền camera của trình duyệt. |
| D04 Khóa, mở khóa, xác nhận xóa giảng viên | UI · 1 | `handleToggleTeacherStatus/handleDeleteTeacher`, B09 | Kết quả có thể là deactivated. |
| D05 Danh sách kho, lọc tòa, phòng, loại, trạng thái và sắp xếp | UI · 1 | `loadLectureHallsForSelect/filterEquipments`, B03 và B13 | Lọc client, chưa đo chi phí hiển thị. |
| D06 Gắn thẻ, nhập tay, nhận chuỗi bàn phím, quét phần cứng, âm báo | UI · 1 | `handleRfidInputKey/onRfidScanned/scanFromPn532Hardware/playScanBeep` | Nhánh kiểm tra EPC dựa vào `res.ok`. Cần phân biệt 404 với các lỗi HTTP khác. |
| D07 Thêm, sửa, xóa thiết bị và phân phòng/dùng chung | UI · 1 | `submitEquipmentEnroll/saveEditEquipment/handleDeleteEquipment`, B14–B15 | Quy tắc DB quyết định kết quả cuối. |
| D08 Xem chi tiết item, lọc, sắp xếp, tự tải lại và hủy | UI · 0 | `renderTransactions/filterTransactions/toggleAutoRefreshTx/handleCancelTransaction` | Timer tùy chọn 5 giây, kiểm tra tải khi nhiều client. |
| D09 Cảnh báo quá hạn | UI · 1 | `isTransactionOverdue`, Date, localStorage | Phiếu active có tuổi vượt ngưỡng, mặc định 4 giờ theo trình duyệt. |
| D10 KPI, top 5 thiết bị sự cố và giáo viên mượn | UI · 1 | `loadReports/renderReportsKpis/renderTopTables`, Promise.all | Đếm sự cố theo thiết bị, loại phiếu hủy khỏi xếp hạng mượn. Cần thống nhất kỳ báo cáo. |
| D11 Lọc sự cố và ghi nhận khắc phục | UI · 1 | `filterIncidents/resolveIncidentFromWeb` → PATCH thiết bị | Phạm vi đóng theo thiết bị. |
| D12 Xuất ba CSV | UI · 1 | `exportEquipmentsCsv/exportTransactionsCsv/exportIncidentsCsv` → `csvCell/exportCsv` | Xuất toàn bộ mảng cache tương ứng, tải lại nếu rỗng. Bộ lọc giao diện không giới hạn dòng xuất. |

## E. Lệnh, thử nghiệm và mã chưa xác định caller

| ID và mục đích | Trạng thái · mức | File, symbol và dependency | Giới hạn / chưa xác minh |
|---|---|---|---|
| E01 Chuẩn bị môi trường, mở giao diện | Lệnh · 2 | [scripts/setup_local.sh](../../scripts/setup_local.sh), [scripts/open_admin.sh](../../scripts/open_admin.sh), pip/npm/make và Python HTTP server và trình duyệt | Web Admin dùng 8081, API mặc định dùng 3002. |
| E02 Chuyển mã, khởi động Jetson | Lệnh · 1 | [scripts/sync_and_run.sh](../../scripts/sync_and_run.sh), [scripts/start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), SSH, rsync, Bash | Loại `kiosk/data/` và các file môi trường backend trừ `.env.example`. Launcher đọc `runtime.env` trên máy đích. |
| E03 Tạo schema và seed | Lệnh · 1 | [backend/src/data-source.ts](../../backend/src/data-source.ts), [backend/src/database/seed.ts](../../backend/src/database/seed.ts), [backend/package.json](../../backend/package.json), TypeORM CLI | Seed tự bật synchronize. Migration ban đầu cần đối chiếu DB cũ. |
| E04 CRUD giảng viên, chụp lại mặt | Lệnh · 1 | [scripts/manage_teachers.sh](../../scripts/manage_teachers.sh), [kiosk/cli/scan_face_teacher.py](../../kiosk/cli/scan_face_teacher.py), curl/jq và camera | Đường dẫn vector phụ thuộc máy lưu file. |
| E05 CRUD kho, quét hoặc sinh EPC | Lệnh · 1 | [scripts/manage_equipments.sh](../../scripts/manage_equipments.sh), [kiosk/cli/scan_rfid_equipment.py](../../kiosk/cli/scan_rfid_equipment.py), urllib và C | `check_epc_exists` trả None với nhiều lỗi. Chưa thấy helper gửi khóa như shell. |
| E06 Liệt kê, gán, gỡ thẻ quản lý theo tòa | Lệnh · 1 | [scripts/set_master_key.sh](../../scripts/set_master_key.sh), [tools/admin/set_master_key.py](../../tools/admin/set_master_key.py), urllib | Cần kiểm tra sau đổi hoặc thu hồi thẻ. |
| E07 Quét thẻ quản lý và tạo dữ liệu tòa khi cần | Lệnh · 1 | [scripts/scan_master_key.sh](../../scripts/scan_master_key.sh), [tools/admin/scan_master_key.py](../../tools/admin/scan_master_key.py), SSH, C, API | Có thao tác dừng tiến trình đọc cạnh tranh. |
| E08 Giả lập mạng, giảng viên, thẻ, reset | Thử · 1 | [kiosk/tests/run_kiosk_simulator.py](../../kiosk/tests/run_kiosk_simulator.py), PyQt5, `SimulatorBackend`, SQLite tạm | Mô phỏng trong RAM, khác PostgreSQL và cảm biến thật. |
| E09 Phím giả lập, thẻ web mẫu | Thử · 2 | [keyPressEvent](../../kiosk/ui/kiosk_app.py), [simulateDemoTag](../../web_admin/index.html) | Phím demo kiosk phụ thuộc cờ hoặc simulator. Web có nút sinh mã riêng. |
| E10 Test backend | Thử · 0 | [backend/vitest.config.ts](../../backend/vitest.config.ts), [backend/test/app.e2e-spec.ts](../../backend/test/app.e2e-spec.ts), Vitest, Supertest | Test app khởi tạo riêng. Chưa bao phủ toàn cấu hình bootstrap. |
| E11 Test offline và live | Thử · 0 | [kiosk/tests/test_offline_sync.py](../../kiosk/tests/test_offline_sync.py), unittest, mock hoặc HTTP | `--live` cần backend riêng, có ghi dữ liệu mẫu. |
| E12 Kiểm tra camera và mẫu khuôn mặt | Thử · 2 | [kiosk/tests/test_camera.py](../../kiosk/tests/test_camera.py), [kiosk/tests/test_celeba_match.py](../../kiosk/tests/test_celeba_match.py), OpenCV, FaceEngine | Kiểm tra thủ công, chưa có ma trận nhầm lẫn. |
| E13 Tải LFW và CelebA | Thử · 2 | [tools/benchmark/download_lfw.py](../../tools/benchmark/download_lfw.py), [tools/benchmark/download_celeba.py](../../tools/benchmark/download_celeba.py), datasets, Pillow | Cần xác nhận nguồn và cách chia tập thực tế. |
| E14 Đo detector | Thử · 1 | [run_test](../../tools/benchmark/test_accuracy.py), HOG và bộ đếm thời gian | Đếm ảnh có mặt, chưa đo nhận đúng danh tính. |
| E15 Tạo NPZ, dữ liệu demo và tái tạo vector | Thử · 2 | [tools/benchmark/extract_celeba_db.py](../../tools/benchmark/extract_celeba_db.py), [tools/benchmark/clean_and_rebuild_real_db.py](../../tools/benchmark/clean_and_rebuild_real_db.py), multiprocessing, API/SQL | Script extract có fallback ngẫu nhiên, script rebuild chỉ lấy phần khớp. Có thể ghi đè dữ liệu. |
| E16 Chuyển trạng thái kho qua hàm riêng | Rời · 2 | [changeStatus](../../backend/src/equipments/equipments.service.ts), [backend/src/equipments/equipments.service.spec.ts](../../backend/src/equipments/equipments.service.spec.ts) | Tìm thấy caller trong test, chưa thấy controller hoặc luồng mượn sử dụng. |
| E17 Tra Admin theo username và modal ảnh | Rời · 3 | [AdminsService.findByUsername](../../backend/src/admins/admins.service.ts), [openPhotoModal](../../web_admin/index.html) | Chưa tìm thấy caller chính. SuperManager có route riêng. |
| E18 Helper hàng đợi và quét đơn | Rời · 2 | [enqueue, get_conflicts](../../kiosk/core/offline_store.py), [trigger_sync_now](../../kiosk/core/data_manager.py), [scan_single_tag](../../kiosk/iot/rfid_service.py) | Có định nghĩa, chưa tìm được lời gọi trực tiếp trong luồng chính. Các hàm record tự ghi queue. |
| E19 Wrapper HTTP bổ sung | Rời · 3 | [enroll_teacher_web, get_teacher_stats, get_teacher_by_id, set_teacher_status, update_teacher_embedding](../../kiosk/core/api_client.py) | API có thể được gọi bằng JS hoặc shell độc lập với wrapper Python. |

**X — Phạm vi kiểm kê.** Danh sách dựa trên mã tại [00](00_PROJECT_OVERVIEW.md). Đối chiếu 56 bộ phương thức, đường dẫn và handler ở phụ lục với 8 controller cho kết quả trùng khớp. Trạng thái triển khai cần xác nhận trên máy đích.

## F. Phụ lục route

Mỗi bảng dẫn trực tiếp đến controller tương ứng. Bảng phản ánh khai báo tĩnh, chưa thử đủ các tổ hợp HTTP, quyền và tham số.

### [admins · 5 route](../../backend/src/admins/admins.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/admins` | `findAll` |
| `GET /api/admins/:id` | `findOne` |
| `POST /api/admins` | `create` |
| `PATCH /api/admins/:id` | `update` |
| `DELETE /api/admins/:id` | `remove` |

### [AppController · 1 route](../../backend/src/app.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/health` | `getHealth` |

### [equipments · 10 route](../../backend/src/equipments/equipments.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/equipments` | `findAll` |
| `GET /api/equipments/epc/:epc` | `findByEpc` |
| `GET /api/equipments/scan/hardware` | `scanHardware` |
| `GET /api/equipments/incidents` | `findAllIncidents` |
| `GET /api/equipments/:id/incidents` | `findEquipmentIncidents` |
| `GET /api/equipments/:id` | `findOne` |
| `POST /api/equipments` | `create` |
| `PATCH /api/equipments/:id` | `update` |
| `PUT /api/equipments/:id` | `fullUpdate` |
| `DELETE /api/equipments/:id` | `remove` |

### [lecture-halls · 6 route](../../backend/src/lecture-halls/lecture-halls.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/lecture-halls` | `findAll` |
| `GET /api/lecture-halls/code/:code` | `findByCode` |
| `GET /api/lecture-halls/:id` | `findOne` |
| `POST /api/lecture-halls` | `create` |
| `PATCH /api/lecture-halls/:id` | `update` |
| `DELETE /api/lecture-halls/:id` | `remove` |

### [managers · 7 route](../../backend/src/managers/managers.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/managers` | `findAll` |
| `GET /api/managers/code/:code` | `findByCode` |
| `GET /api/managers/rfid/:epc` | `findByRfid` |
| `GET /api/managers/:id` | `findOne` |
| `POST /api/managers` | `create` |
| `PATCH /api/managers/:id` | `update` |
| `DELETE /api/managers/:id` | `remove` |

### [super-managers · 6 route](../../backend/src/super-managers/super-managers.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/super-managers` | `findAll` |
| `GET /api/super-managers/username/:username` | `findByUsername` |
| `GET /api/super-managers/:id` | `findOne` |
| `POST /api/super-managers` | `create` |
| `PATCH /api/super-managers/:id` | `update` |
| `DELETE /api/super-managers/:id` | `remove` |

### [teachers · 14 route](../../backend/src/teachers/teachers.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/teachers` | `findAll` |
| `GET /api/teachers/code/:code` | `findByCode` |
| `GET /api/teachers/:id/stats` | `getStats` |
| `GET /api/teachers/:id` | `findOne` |
| `POST /api/teachers` | `create` |
| `POST /api/teachers/enroll-web` | `enrollWeb` |
| `GET /api/teachers/face-db/info` | `getFaceDbInfo` |
| `GET /api/teachers/face-db/download` | `downloadFaceDb` |
| `GET /api/teachers/:id/photo` | `getPhoto` |
| `PATCH /api/teachers/:id` | `update` |
| `PUT /api/teachers/:id` | `fullUpdate` |
| `PATCH /api/teachers/:id/embedding` | `updateEmbedding` |
| `PATCH /api/teachers/:id/status` | `setStatus` |
| `DELETE /api/teachers/:id` | `remove` |

### [transactions · 7 route](../../backend/src/transactions/transactions.controller.ts)

| Phương thức và đường dẫn | Handler |
|---|---|
| `GET /api/transactions` | `findAll` |
| `GET /api/transactions/active` | `findAllActive` |
| `GET /api/transactions/active/teacher/:teacherId` | `findActiveByTeacher` |
| `GET /api/transactions/:id` | `findOne` |
| `POST /api/transactions/borrow` | `borrow` |
| `POST /api/transactions/return` | `processReturn` |
| `DELETE /api/transactions/:id/cancel` | `cancel` |
