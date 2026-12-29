# Mức độ sẵn sàng cho báo cáo và bảo vệ

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · [01](01_SYSTEM_ARCHITECTURE.md) · [02](02_TECHNOLOGY_STACK.md) · [03](03_CODEBASE_MAP.md) · [04](04_FUNCTIONAL_INVENTORY.md) · [05](05_KNOWLEDGE_MAP.md) · **06** · [07](07_OPEN_QUESTIONS.md)

**K.** Build và 48 ca kiểm thử trên máy phát triển đã đạt.

**S.** Có thể viết bản thảo về kiến trúc, hiện thực và luồng nghiệp vụ. Phần đánh giá nhận dạng, khả năng duy trì dịch vụ khi mất mạng và hiệu năng trên thiết bị còn thiếu phép đo gắn với bản mã cụ thể. Không chấm điểm phần trăm hoàn thành vì chưa có bộ tiêu chí nghiệm thu được xác nhận.

## 1. Ma trận nội dung báo cáo

| Phần dự kiến | Viết được ngay từ chứng cứ tĩnh (X) | Phần còn thiếu (C) |
|---|---|---|
| Bài toán, phạm vi, tác nhân | Mượn, trả, quản lý kho, giảng viên, lịch sử và sự cố. Xem [KioskUI](../../kiosk/ui/kiosk_app.py), [Web Admin](../../web_admin/index.html) và [bảng chức năng](04_FUNCTIONAL_INVENTORY.md). | Quy trình thủ công trước đây, đối tượng khảo sát, quy mô, số liệu nền, tiêu chí thành công và phạm vi do giảng viên hướng dẫn duyệt. |
| Cơ sở công nghệ | Nhận ảnh, HOG, gọi hàm trích vector, khoảng cách, I2C, Qt, REST, SQLite và transaction. [02](02_TECHNOLOGY_STACK.md) | Tài liệu học thuật về thuật toán và mô hình đúng phiên bản, cơ sở chọn công nghệ và so sánh phương án. Cần nguồn ngoài repository cho phần tổng quan nghiên cứu. |
| Phân tích và thiết kế | Ranh giới tiến trình, sơ đồ dữ liệu, luồng mượn/trả, trạng thái hàng đợi tại [01](01_SYSTEM_ARCHITECTURE.md). | Sơ đồ triển khai vật lý đã kiểm tra, phân quyền mong muốn, ngoại lệ nghiệp vụ và quy trình xử lý xung đột. |
| Hiện thực | Từ signal đến UI, từ DTO đến DB, từ lệnh local đến replay. Dùng [03](03_CODEBASE_MAP.md) và [04](04_FUNCTIONAL_INVENTORY.md) làm mục lục dẫn chứng. | Chốt bản mã demo, giải thích phần tự phát triển, phần dùng thư viện, lý do các ngưỡng và chính sách. |
| Kiểm thử và đánh giá | Kết quả build, 42 ca backend và 6 ca offline ở mục 2. Có thể mô tả phạm vi đo của từng script. | Môi trường, dữ liệu hợp lệ, kết quả chạy có thể tái lập, trường hợp thất bại, so sánh với yêu cầu. |
| Kết luận, hạn chế | Nêu rõ giới hạn về xác nhận hiện vật, tính nhất quán nhiều kiosk, phân quyền và độ bao phủ phép đo. | Đóng góp định lượng chỉ có thể kết luận sau thực nghiệm. Chưa có bằng chứng về thời gian tiết kiệm so với quy trình cũ. |

## 2. Đọc đúng bằng chứng hiện có

### Mã hiện tại đo được gì về khuôn mặt?

| Đường chạy (X) | Thao tác thực hiện | Giới hạn khi diễn giải |
|---|---|---|
| [process_image và run_test](../../tools/benchmark/test_accuracy.py) | Dùng `face_locations` với HOG, đếm ảnh có ít nhất một vùng mặt, phân biệt một và nhiều vùng, đo thời gian. | Không đối chiếu bounding box chuẩn hay nhãn danh tính. Ảnh không đọc được cũng trả về 0 vùng và được tính vào `failed_count`. |
| [test_celeba_match.py](../../kiosk/tests/test_celeba_match.py) | Gọi `match_face` trên vector và một số mẫu ảnh chỉ định trong script. | Có thể xem kết quả từng mẫu. Chưa có thống kê đại diện cho toàn bộ người đã đăng ký và người ngoài tập. |
| [CameraThread.run](../../kiosk/ui/kiosk_app.py) và [match_face](../../kiosk/ai/face_engine.py) | Thu nhỏ frame, đặt upsample 0, chọn vùng mặt, trích vector và xét khoảng cách theo nhóm. | Quy trình camera khác script đếm vùng trên ảnh tĩnh. Thời gian của detector chỉ là một phần thời gian hoàn tất phiên. |

**X.** Trong `run_test`, biến `frr` được tính bằng `failed_count / total_images × 100`. Phép tính này gộp lỗi đọc ảnh với các ảnh không phát hiện vùng mặt. Không có bước kiểm tra người đã đăng ký có bị từ chối sai hay không.

**C.** Chưa xác minh tỷ lệ phát hiện, nhận đúng, nhận nhầm, từ chối hay độ trễ của phiên bản hiện tại. Cần đo T4 và T5, ghi rõ phiên bản chạy, cấu hình camera và cách xử lý ảnh không đọc được.

**Vấn đề nguồn dữ liệu.** [tools/benchmark/extract_celeba_db.py](../../tools/benchmark/extract_celeba_db.py) có nhánh sinh vector ngẫu nhiên 128 chiều khi thiếu vector, ghi NPZ và có lệnh ghi DB. [tools/benchmark/clean_and_rebuild_real_db.py](../../tools/benchmark/clean_and_rebuild_real_db.py) có cách lọc khác. Chưa biết tệp nào đã tạo gallery đang dùng. Cần truy vết trước khi đo. Không đưa ảnh, vector, danh sách người hay định danh thẻ vào phụ lục công khai.

### Kiểm thử có trong repository

| Chứng cứ tĩnh (X) | Mức bao phủ có thể xác nhận khi đọc | Giới hạn (C) |
|---|---|---|
| 42 khai báo `it` trong [controller (1)](../../backend/src/app.controller.spec.ts), [equipments (18)](../../backend/src/equipments/equipments.service.spec.ts), [teachers (14)](../../backend/src/teachers/teachers.service.spec.ts), [transactions (9)](../../backend/src/transactions/transactions.service.spec.ts) | Có kiểm tra controller và logic service với các dependency được thay thế ở unit test. | Số khai báo không cho biết pass rate, coverage hay hành vi khóa DB thật. |
| 2 khai báo `it` tại [backend/test/app.e2e-spec.ts](../../backend/test/app.e2e-spec.ts) | Health, mượn cạnh tranh, trả sai tham chiếu, trả lặp, bảo toàn lịch sử. Có thao tác DB và dọn dữ liệu. | Test tự tạo Nest app và đặt prefix. Chưa đi qua đầy đủ middleware, CORS và `ValidationPipe` của [backend/src/main.ts](../../backend/src/main.ts). |
| 6 hàm `test_*` và đường chạy live riêng tại [kiosk/tests/test_offline_sync.py](../../kiosk/tests/test_offline_sync.py) | FIFO, mất phản hồi, conflict, sự cố, thiếu món, ràng buộc xóa và khác tòa. | Fixture giả lập và chế độ live có phạm vi khác nhau. Chế độ live ghi dữ liệu. |
| [kiosk/tests/run_kiosk_simulator.py](../../kiosk/tests/run_kiosk_simulator.py) | `SimulatorBackend` và bảng điều khiển cung cấp dữ liệu, sự kiện thử cho giao diện kiosk. | Cần kiểm chứng riêng camera, đầu đọc, cảm ứng và tiến trình thật khi chạy cùng lúc. |

**K — Kết quả ngày 29/12/2026.** Chạy trên máy phát triển với Node.js 24.24.0, Vitest 4.1.12 và Python 3.12.9. Bản mã và dấu vân tay ghi tại [00](00_PROJECT_OVERVIEW.md).

| Lệnh từ thư mục gốc | Kết quả | Phạm vi |
|---|---|---|
| `npm --prefix backend run build` | Thành công | Biên dịch NestJS. |
| `npm --prefix backend test` | 42/42 ca đạt trong 4 file | Controller và service với dependency giả lập. |
| `python3 kiosk/tests/test_offline_sync.py` | 6/6 ca đạt | SQLite và `MockAPIClient`, gồm mất phản hồi sau ghi, FIFO, conflict và trả thiếu. |

**C.** Lần kiểm tra này chưa chạy E2E PostgreSQL, migration trên DB, chế độ `--live`, benchmark nhận diện hay thiết bị thật. Các phép đo T1–T8 cần biên bản riêng theo từng môi trường.

## 3. Rủi ro cần phân tích sâu

Mức P0 nên giải quyết về bằng chứng hoặc giới hạn phạm vi trước khi chốt báo cáo. P1 cần làm rõ khi chuẩn bị demo. Hệ quả dưới đây là **S**, chưa phải lỗi đã tái hiện.

| Mức | Quan sát (X) và nguồn | Hệ quả cần kiểm tra |
|---|---|---|
| P0 | [SuperManagersService](../../backend/src/super-managers/super-managers.service.ts) chỉ trim giá trị xác thực trước khi lưu. [Entity](../../backend/src/super-managers/super-manager.entity.ts) dùng cột text nullable, chưa thấy loại khỏi truy vấn. [Controller](../../backend/src/super-managers/super-managers.controller.ts) trả entity. | Nếu có nhập giá trị, có nguy cơ lưu và trả lại nguyên văn. Chưa xác nhận dữ liệu thật hay phản hồi runtime. Trong T7 chỉ kiểm tra sự hiện diện của trường bằng dữ liệu giả, không lưu giá trị. |
| P0 | [match_face](../../kiosk/ai/face_engine.py) dùng 0,44 và 0,28, ưu tiên nhóm thường theo tên. [kiosk/core/config.py](../../kiosk/core/config.py) mặc định 0,42. | Thay cấu hình có thể không làm đổi quyết định. Kết quả có thể khác ứng viên gần nhất toàn cục. Chưa thấy bước kiểm tra liveness trong [camera](../../kiosk/ui/kiosk_app.py). |
| P0 | [processReturn](../../backend/src/transactions/transactions.service.ts) đóng phiếu có món thiếu và ghi sự cố. [UI](../../kiosk/ui/kiosk_app.py) cho tích chọn. | Nhầm thao tác có thể đổi kho sang lost. Trạng thái phần mềm chưa chứng minh đã bàn giao vật lý. |
| P0 | [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py) có nhánh trả khi thiếu phiếu cache. [backend/src/transactions/dto/return.dto.ts](../../backend/src/transactions/dto/return.dto.ts) cho phép thiếu `borrowRef` và `lectureHallId`. | Cần thử replay sau khi đã phát sinh phiếu mới cùng giáo viên. Không khẳng định mọi lệnh cũ luôn bị chặn. |
| P0 | [flush_pending_queue](../../kiosk/core/data_manager.py) tách conflict, [UI](../../kiosk/ui/kiosk_app.py) có chỉ báo. Chưa thấy màn xử lý từng bản ghi. | Hai máy có thể chấp nhận local cùng một món. Cần quy trình xác định ai đang giữ và đối soát lệnh bị từ chối. |
| P0 | [backend/src/main.ts](../../backend/src/main.ts) dùng khóa chung có điều kiện. [backend/src/teachers/teachers.controller.ts](../../backend/src/teachers/teachers.controller.ts) có đường ảnh và face DB. | Cần xác nhận phạm vi người được phép truy cập, lưu giữ, thu hồi và xóa bản sao. Không suy ra quyền từng người từ tên module. |
| P1 | [scanRfidHardware](../../backend/src/equipments/equipments.service.ts) gọi `rfid_reader_c --once` với timeout 15 giây. [main.c](../../kiosk/iot/src/main.c) thoát sau UID đầu tiên khi bật cờ. | Kiểm tra binary đã biên dịch, quyền I2C và khả năng tranh chấp đầu đọc với kiosk. Thử riêng trường hợp không đưa thẻ vào. |
| P1 | [backend/src/transactions/transaction.entity.ts](../../backend/src/transactions/transaction.entity.ts) có unique index cho mã lệnh, index giáo viên/trạng thái thông thường. [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts) khóa giáo viên khi mượn và có đường trả kết quả cũ theo mã lệnh và giáo viên. | Cần thử đồng thời mượn, khóa tài khoản, hủy và trả. Không coi dùng lại mã lệnh với payload khác là phép kiểm tra toàn vẹn payload. |
| P1 | [enrollWeb](../../backend/src/teachers/teachers.service.ts) phối hợp file Python và DB. [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) có bản NPZ local. | Lỗi giữa hai bước hoặc máy offline lâu có thể để hồ sơ và vector khác phiên bản. |
| P1 | [backend/src/database/seed.ts](../../backend/src/database/seed.ts) bật synchronize, [backend/src/database/migrations/1798416000000-InitialSchema.ts](../../backend/src/database/migrations/1798416000000-InitialSchema.ts) đã được Git theo dõi. | Thử khởi tạo DB trống và kiểm tra tương thích schema cũ trên bản sao riêng. |
| P1 | [KioskAPIClient](../../kiosk/core/api_client.py) dùng session có thể chứa khóa khi dò lại qua `/equipments`. [config.py](../../kiosk/core/config.py) chọn ứng viên theo cổng TCP. | Kiểm tra máy chủ đích khi có nhiều máy cùng mở cổng 3002. Đối chiếu cấu hình URL cố định trên máy demo. |
| P1 | [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py) giới hạn lịch sử trước khi lọc theo tòa. [web_admin/index.html](../../web_admin/index.html) tính KPI và quá hạn phía client. | Hai màn hình có thể khác tập dữ liệu, kỳ thống kê, đồng hồ và cấu hình. Cần giải thích mẫu số khi báo cáo. |

## 4. Kế hoạch thực nghiệm đề xuất (S, chưa chạy)

Chốt trước tiêu chí đạt với người hướng dẫn. Với từng loạt ghi mã bản dựng, môi trường, cấu hình liên quan đã ẩn giá trị riêng, tiền điều kiện, số mẫu và lần lặp, kỳ vọng, kết quả thực, số lỗi và giới hạn. Phân biệt dữ liệu mô phỏng và phần cứng thật.

| Mã | Thiết kế thí nghiệm | Chỉ số và bằng chứng cần thu |
|---|---|---|
| T1 | Lập ma trận mượn/trả đủ, thiếu, nhầm, hỏng, mất, khác tòa, hủy, đóng sự cố. Chạy online và offline trên fixture tương đương. | So sánh từng phiếu, item, thiết bị, incident và hàng đợi với [bảng trạng thái](01_SYSTEM_ARCHITECTURE.md). Ghi số ca đúng/tổng và mọi sai khác. |
| T2 | Hai client cùng mượn một món hoặc cùng giáo viên mượn hai món. Lặp yêu cầu khi mất phản hồi sau commit. Trả lặp và trả với tham chiếu cũ. | Số phiếu active, lần ghi kho, số incident trùng, phản hồi mỗi client. Kiểm tra sau khi mọi request kết thúc. |
| T3 | Thử cache trống, mất mạng giữa phiên, khởi động lại có pending, hai kiosk offline, lỗi xác thực, lỗi nghiệp vụ, phục hồi mạng. | Đếm lệnh từng trạng thái, độ trễ từ khi phục hồi đến xác nhận, lệnh còn treo, thao tác đối soát và chênh lệch local/server. |
| T4 | Tách ảnh đăng ký, hiệu chỉnh và đánh giá. Dùng ảnh truy vấn khác phiên cho danh tính đã đăng ký và nhóm người ngoài gallery. Phân tầng ánh sáng, góc, khoảng cách và số mặt. | Báo riêng phát hiện, nhận đúng, nhận nhầm, từ chối, timeout theo nhóm. Ghi số người, số lượt và ngưỡng. Tránh dùng cùng ảnh để đăng ký và kiểm tra. |
| T5 | Trên máy đích, đo từng bước thu hình, phát hiện, encoding, matching khi tăng số vector, tra cứu API và hiển thị. Tách khởi động nguội và máy đã chạy ổn định. | p50/p95 theo ms kèm số mẫu, FPS hiển thị, CPU, RAM và tỷ lệ timeout. Đo riêng thời gian từ khi bắt đầu phiên đến kết quả. |
| T6 | Đọc thẻ đơn, giữ thẻ lâu, quét liên tiếp, rút đầu đọc rồi kết nối lại. Thử `--once` khi có thẻ và khi hết 15 giây, sau đó thử cùng lúc với kiosk. So sánh kiosk, CLI và Web Admin trên đúng máy sở hữu I2C. | Lần đọc đúng/lần đưa thẻ, trùng, bỏ sót, timeout, thời gian đến UI và khả năng phục hồi. |
| T7 | Chạy bản demo với cấu hình thực trên môi trường thử. So sánh `/health` với `/teachers` khi thiếu, sai và đúng khóa. Kiểm tra quyền theo vai trò dự kiến, thao tác đăng ký, khóa, xóa và làm mới NPZ trên hai máy. | Ma trận quyền dự kiến/thực tế, thời gian cập nhật, bản sao tồn dư, hành vi khi lỗi ghi file hoặc DB. Chỉ lưu kết quả đã ẩn dữ liệu. |
| T8 | Tái lập từ bản mã đã chốt và DB thử trống. Kiểm tra lại trên bản sao schema cũ. Đối chiếu mã tòa, trạng thái và số bản ghi trước/sau. | Biên bản cài đặt, phiên bản, khác biệt schema, dữ liệu mẫu, khả năng khôi phục và ca demo đầu tiên. |

**Cách tính cho T4.** Với nhận dạng 1:N, lấy số lượt người đã đăng ký được chấp nhận đúng danh tính chia tổng lượt người đã đăng ký. Báo riêng tỷ lệ gán sai và từ chối trên cùng mẫu số. Với người ngoài gallery, lấy số lượt bị gán bất kỳ danh tính nào chia tổng lượt ngoài gallery. Quy định trước cách tính lượt không phát hiện mặt và timeout, giữ chúng trong thống kê đầu cuối. Nếu báo riêng matching trên các lượt đã có vector, phải ghi mẫu số mới. FAR/FRR của phép xác minh 1:1 cần giao thức cặp danh tính riêng.

## 5. Câu hỏi phản biện và cách trình bày

| Câu hỏi có thể gặp (S) | Dẫn chứng nên trình bày |
|---|---|
| Phần nào thực sự chạy ở biên? Khi tắt server còn làm được gì? | Vẽ lại [01](01_SYSTEM_ARCHITECTURE.md). Nêu điều kiện có NPZ, cache và các lệnh được hỗ trợ. Cho xem T3. |
| Tại sao chọn ngưỡng đó? Có nhận nhầm người lạ không? | Chỉ ra điều kiện quyết định và hai lối đăng ký tại [02](02_TECHNOLOGY_STACK.md). Nếu chưa có T4, nói rõ chưa hiệu chỉnh được bằng thực nghiệm. |
| Tại sao dùng NumPy vẫn tăng thời gian khi thêm người? | Giải thích số hàng vector, O(ND), mảng tạm và đường đo T5. |
| Mất mạng sau khi server đã ghi thì sao? | Vẽ lại đường đi của `clientTxId`, unique index và replay. Dùng T2 để giới hạn kết luận. |
| Làm sao chứng minh đã trả đúng món? | Tách xác nhận của người dùng, UID quét, đối chiếu phiếu và kiểm kê vật lý. Dùng T1 và T6. |
| Phần nào là đóng góp của sinh viên? | Chỉ ra mã điều phối, đối soát, đồng bộ và tích hợp thực tế. Xác nhận quyền tác giả, công cụ và thư viện trước khi nhận đóng góp. |

Danh sách bằng chứng cần chốt và thứ tự thực hiện được theo dõi tại [07](07_OPEN_QUESTIONS.md).
