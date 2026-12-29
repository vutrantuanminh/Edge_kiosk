# Công nghệ, dependency và môi trường triển khai

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · [01](01_SYSTEM_ARCHITECTURE.md) · **02** · [03](03_CODEBASE_MAP.md) · [04](04_FUNCTIONAL_INVENTORY.md) · [05](05_KNOWLEDGE_MAP.md) · [06](06_THESIS_READINESS.md) · [07](07_OPEN_QUESTIONS.md)

## 1. Cách hiểu các phiên bản

**X.** Bảng Node.js ghi phiên bản trong [package-lock.json](../../backend/package-lock.json) theo `packages/node_modules/...`. Khoảng phiên bản và lệnh nằm ở [backend/package.json](../../backend/package.json). Python chỉ quy định cận dưới trong [kiosk/requirements.txt](../../kiosk/requirements.txt). **C.** Cần thu riêng phiên bản cài đặt trên máy chạy demo, kể cả OS, firmware và driver. Các con số dưới đây không phải kết quả đo hiệu năng.

| Thành phần | Phiên bản trong lockfile | Cách dùng và nguồn |
|---|---|---|
| TypeScript, Node.js | `typescript` 6.0.3 | Máy kiểm thử dùng Node.js 24.24.0. ESM, `nodenext`, ES2023, decorator metadata, `strict` và tắt `strictPropertyInitialization`. `nest build` xuất `dist`, `start:prod` gọi `node dist/main`. [backend/tsconfig.json](../../backend/tsconfig.json), [backend/tsconfig.build.json](../../backend/tsconfig.build.json) |
| NestJS và Express | `@nestjs/core` 12.2.0, `@nestjs/platform-express` 12.2.0, `express` 5.3.0 | DI, module, controller, body parser JSON và URL-encoded giới hạn 25 MB. `express` được import trực tiếp, hiện diện trong lockfile qua cây dependency. [backend/src/main.ts](../../backend/src/main.ts) |
| Config | `@nestjs/config` 12.0.1, `dotenv` 18.0.9 | `ConfigModule.forRoot`, `registerAs`, cấu hình DB riêng cho app và CLI. [backend/src/config/database.config.ts](../../backend/src/config/database.config.ts), [backend/src/data-source.ts](../../backend/src/data-source.ts) |
| Persistence | `@nestjs/typeorm` 12.0.2, `typeorm` 1.1.2, `pg` 8.23.1 | Repository, relation, transaction, pessimistic lock, migration. `pg` là driver. Phiên bản PostgreSQL của máy đích cần kiểm chứng. [backend/src/app.module.ts](../../backend/src/app.module.ts), [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts) |
| Validation | `class-validator` 0.15.1, `class-transformer` 0.5.1 | DTO mượn kiểm tra UUID, mảng khác rỗng và duy nhất. DTO trả có nested incidents. Các điều kiện phụ thuộc DB nằm ở service. [backend/src/transactions/dto/borrow.dto.ts](../../backend/src/transactions/dto/borrow.dto.ts), [backend/src/transactions/dto/return.dto.ts](../../backend/src/transactions/dto/return.dto.ts) |
| Công cụ | Vitest 4.1.12, Supertest 7.3.1, Oxlint 1.89.0, tsx 4.23.15 | Unit test và E2E dùng config riêng, seed qua tsx. Có lệnh coverage và format trong manifest. Chưa xác nhận coverage. [backend/vitest.config.ts](../../backend/vitest.config.ts), [backend/vitest.config.e2e.ts](../../backend/vitest.config.e2e.ts), [backend/test/app.e2e-spec.ts](../../backend/test/app.e2e-spec.ts) |

## 2. Python và thiết bị biên

| Dependency | Khai báo / sử dụng | Nguồn kiểm chứng |
|---|---|---|
| `PyQt5>=5.15.0` | `QApplication`, `QMainWindow`, `QThread`, `QTimer`, signal, bảng và hộp thoại | [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) |
| `opencv-python>=4.8.0` | VideoCapture, GStreamer khi có hỗ trợ, resize, BGR sang RGB, đọc và ghi ảnh | [kiosk/core/config.py](../../kiosk/core/config.py), [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py) |
| `face_recognition>=1.3.0` | Gọi `face_locations` với HOG và `face_encodings`. Kiosk xử lý theo frame. Phần cài đặt nội bộ mô hình, trọng số, CUDA và phiên bản dlib chưa kiểm chứng. | [CameraThread.run](../../kiosk/ui/kiosk_app.py), [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py) |
| `numpy>=1.24.0` | `float32`, chuẩn hóa L2, norm theo hàng, NPY, NPZ và metadata JSON | [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) |
| `requests>=2.31.0` | `Session`, JSON, timeout, tải file theo chunk, replay | [kiosk/core/api_client.py](../../kiosk/core/api_client.py) |
| `Pillow>=10.0.0` và `datasets>=2.18.0` | Tiện ích tải ảnh benchmark. Có trong requirements dùng chung. | [tools/benchmark/download_lfw.py](../../tools/benchmark/download_lfw.py), [tools/benchmark/download_celeba.py](../../tools/benchmark/download_celeba.py) |
| Thư viện chuẩn | `sqlite3`, `threading`, `uuid`, `subprocess`, `urllib.request` | [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py), [tools/admin/set_master_key.py](../../tools/admin/set_master_key.py) |
| Đường đọc PN532 dự phòng | `board`, `busio` và `adafruit_pn532.i2c` được import có điều kiện. Các module này chưa được liệt kê trực tiếp trong requirements. | [kiosk/iot/rfid_service.py](../../kiosk/iot/rfid_service.py) |

[pyrightconfig.json](../../pyrightconfig.json) đặt đích phân tích Python 3.12. [scripts/setup_local.sh](../../scripts/setup_local.sh) tìm `python3` và gợi ý Python 3.10+ nếu thiếu. Máy kiểm thử dùng Python 3.12.9. Phiên bản và tính tương thích trên Jetson cần xác minh trên máy đích.

## 3. Cấu hình kỹ thuật cần giải thích đúng

| Giai đoạn | Giá trị hoặc thuật toán quan sát được | Ý nghĩa khi bảo vệ |
|---|---|---|
| Phát hiện trực tiếp | Ảnh thu nhỏ theo hệ số 0,5 mỗi chiều, HOG với upsample 0, ưu tiên bounding box lớn nhất. Đổi về tọa độ ảnh gốc, kiểm tra chiều rộng tối thiểu 80 px. | `CameraThread.run` xét khoảng cách thời gian 0,2 s cho detector và 0,4 s cho encoding. Đây là điều kiện lập lịch, không bảo đảm FPS. [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) |
| Trích đặc trưng | Dùng frame RGB gốc với box đã quy đổi, `num_jitters=1`. `FaceEngine` mong đợi ma trận N × 128 và kiểm tra giá trị hữu hạn khi đọc NPZ. | Cần phân biệt phát hiện vị trí, trích vector và quyết định danh tính. [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py), [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py) |
| So khớp | `match_face` chuẩn hóa query khi norm dương, tính `np.linalg.norm(matrix - q, axis=1)`. Dùng chuỗi `(celeba` trong tên viết thường để chia hai nhóm. Ưu tiên ứng viên ngoài nhóm demo nếu d ≤ 0,44, sau đó mới xét demo nếu d ≤ 0,28. | `RECOGNITION_TOLERANCE` mặc định 0,42 được truyền vào, nhưng `tolerance` không tham gia điều kiện quyết định hiện tại. `find_nearest` là hàm khác, dùng argmin toàn cục. [kiosk/core/config.py](../../kiosk/core/config.py), [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) |
| Chống đăng ký trùng | Qua web, bỏ qua cùng mã, so với ngưỡng 0,36 cho nhóm thường và 0,25 cho demo. CLI dùng `find_nearest` và 0,40. | Chính sách hai lối đăng ký khác nhau. Chưa thấy dữ liệu hiệu chỉnh. [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py), [kiosk/cli/scan_face_teacher.py](../../kiosk/cli/scan_face_teacher.py) |
| PN532 | C dùng Linux I2C, mặc định `/dev/i2c-1` và `0x24`. Lệnh đọc yêu cầu tối đa một target. UID được in hex phân cách bằng dấu hai chấm. | `epc` là tên trường ứng dụng. Cần xác nhận loại thẻ và kết quả đọc khi đưa nhiều thẻ vào vùng quét. [kiosk/iot/include/pn532_i2c.h](../../kiosk/iot/include/pn532_i2c.h), [kiosk/iot/src/pn532_i2c.c](../../kiosk/iot/src/pn532_i2c.c), [kiosk/iot/src/main.c](../../kiosk/iot/src/main.c) |

**S — Phân tích chi phí.** Với N vector, D = 128, trừ và tính norm cho N hàng cần O(ND), duyệt chọn ứng viên thêm O(N). Mảng chênh lệch có N × D phần tử. Với D cố định, thời gian tăng tuyến tính theo N. Vector hóa có thể giảm chi phí vòng lặp Python. Cần tách thời gian camera, HOG, encoding và matching khi thực nghiệm.

## 4. Trình duyệt, công cụ và cấu hình vận hành

- [open_admin.sh](../../scripts/open_admin.sh) kiểm tra `http://localhost:8081/` và khởi chạy Python `http.server` trên `0.0.0.0:8081` khi không kết nối được. Trang dùng `location.hostname` để đặt URL API mặc định `http://<hostname>:3002/api`. Khi mở trực tiếp file HTML, giá trị ban đầu là `http://localhost:3002/api`.
- Web Admin là một tài liệu HTML với CSS/JavaScript nội tuyến. `fetch`, `Headers`, `FileReader`, canvas, `getUserMedia`, Web Audio, `localStorage` và `Blob` đảm nhiệm mạng, ảnh, tiếng báo, cài đặt quá hạn và CSV. Chưa thấy bước build frontend riêng. [web_admin/index.html](../../web_admin/index.html)
- Backend dùng `HOST` mặc định `0.0.0.0`, `PORT` mặc định `3002` và prefix `/api`. Cấu hình PostgreSQL, CORS và khóa dùng chung lấy từ môi trường. `NODE_ENV` khác production bật synchronize theo `AppModule`. Production chỉ bật khi cờ đồng bộ được đặt tường minh. `data-source.ts` tắt synchronize, tìm entity theo `./**/*.entity.js` tương đối với module đã build và migration theo `dist/database/migrations/*.js` tương đối với thư mục chạy CLI. File `seed.ts` tự bật. Migration `InitialSchema1798416000000` chứa lệnh tạo bảng và enum. Khả năng nâng cấp DB cũ chưa xác minh. [main.ts](../../backend/src/main.ts), [backend/src/app.module.ts](../../backend/src/app.module.ts), [backend/src/data-source.ts](../../backend/src/data-source.ts), [backend/src/database/seed.ts](../../backend/src/database/seed.ts), [backend/src/database/migrations/1798416000000-InitialSchema.ts](../../backend/src/database/migrations/1798416000000-InitialSchema.ts)
- Kiosk ưu tiên `KIOSK_BACKEND_URL`. Nếu thiếu, dùng `DEFAULT_BACKEND_IP` hoặc `detect_backend_ip` rồi ghép cổng 3002 và `/api`. Máy ngoài Jetson dùng loopback. Trên Jetson, hàm thử danh sách IP có sẵn và các địa chỉ từ `ip neigh`, chọn cổng TCP mở đầu tiên hoặc quay về IP dự phòng. [config.py](../../kiosk/core/config.py)
- `KioskAPIClient` dùng `requests.Session` và thêm `X-Kiosk-Key` nếu có `KIOSK_API_KEY`. Timeout mặc định là 1,5 giây kết nối và 5 giây đọc. `check_health` dùng riêng 1 giây và 1,5 giây. `try_rediscover_backend` bỏ qua dò lại khi có URL hoặc IP cố định. Nếu chỉ đặt khóa, request thử `/equipments` vẫn mang khóa của session. [api_client.py](../../kiosk/core/api_client.py)
- Mã tòa mặc định là `D9`. Seed tạo `GDA`, `GDB` và `GDC`. Đối chiếu `KIOSK_HALL_CODE` với dữ liệu của máy chủ thực tế. [config.py](../../kiosk/core/config.py), [seed.ts](../../backend/src/database/seed.ts)
- Bash dùng SSH/rsync, make và trình biên dịch C, curl/jq cho quản trị. `sync_and_run.sh` loại `data/` khi chuyển kiosk và bỏ qua file môi trường backend trừ `.env.example`. Script chuyển cả `web_admin/`. `start_kiosk_jetson.sh` nạp `${XDG_CONFIG_HOME:-$HOME/.config}/edge-kiosk/runtime.env` nếu đọc được, biên dịch driver, kiểm tra quyền I2C, dùng flock nếu có và có nhánh khởi động backend dev. Việc có script chưa xác nhận cấu hình dịch vụ đang chạy. [scripts/sync_and_run.sh](../../scripts/sync_and_run.sh), [scripts/start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [scripts/manage_equipments.sh](../../scripts/manage_equipments.sh), [kiosk/iot/Makefile](../../kiosk/iot/Makefile)
- `extract_celeba_db.py` gọi Docker và psql trong công cụ tạo dữ liệu. **C** — Chưa có căn cứ cho việc mọi thành phần được triển khai bằng container. [tools/benchmark/extract_celeba_db.py](../../tools/benchmark/extract_celeba_db.py)

Khi thu bằng chứng máy thật, chỉ ghi phiên bản và đặc tính cần thiết, trạng thái bật/tắt các chế độ và sơ đồ vai trò máy. Ẩn thông tin nhận dạng, địa chỉ riêng và giá trị xác thực.
