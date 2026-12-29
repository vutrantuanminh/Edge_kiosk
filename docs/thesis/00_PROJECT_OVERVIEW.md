# Tổng quan dự án và phạm vi khảo sát

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026.

**00** · [01](01_SYSTEM_ARCHITECTURE.md) · [02](02_TECHNOLOGY_STACK.md) · [03](03_CODEBASE_MAP.md) · [04](04_FUNCTIONAL_INVENTORY.md) · [05](05_KNOWLEDGE_MAP.md) · [06](06_THESIS_READINESS.md) · [07](07_OPEN_QUESTIONS.md)

Edge Kiosk hỗ trợ giảng viên mượn và hoàn trả thiết bị giảng đường. Kiosk nhận diện khuôn mặt, đọc thẻ, đối chiếu phiếu và lưu lệnh cục bộ khi gián đoạn kết nối. Web Admin cho phép quản lý danh mục, giao dịch và sự cố. Backend quản lý dữ liệu chung trên PostgreSQL. Mốc bảo vệ **29/01/2027** do người thực hiện đồ án cung cấp.

## 1. Bản mã được khảo sát

| Quan sát trước khi tạo tài liệu | Căn cứ |
|---|---|
| Nhánh `refactor/restructure-kiosk` tại `ef2d022`, commit ngày 29/12/2026 lúc 14:10:23 UTC+7. | Bản khảo sát 28/12 dựa trên `713105c` cùng các sửa đổi local. Bản này tích hợp `c734039` (Jetson, RFID) và `f05dc5f` (giao diện kiosk và Web Admin). |
| Ba file mã có thay đổi so với HEAD trước khi cập nhật tài liệu. | `git diff HEAD` cho thấy chỉ thay đổi chú thích trong [start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [config.py](../../kiosk/core/config.py) và [api_client.py](../../kiosk/core/api_client.py). Dấu vân tay bên dưới tính cả các chú thích này. |
| [Migration khởi tạo](../../backend/src/database/migrations/1798416000000-InitialSchema.ts) đã được Git theo dõi. | `ef2d022` chứa migration, các sửa đổi nghiệp vụ và bộ thesis ban đầu. Tình trạng schema trên máy demo cần đối chiếu riêng. |

**Dấu vân tay của bản mã và cấu hình** gồm 117 file, SHA-256 `ae306574ea0194310e545702a660645d187e90e21f204a662db2e9ff7ff085bb`. Để đối chiếu, lấy danh sách `git ls-files -co --exclude-standard -z`, chỉ giữ file tồn tại, bỏ `docs/`, `dataset/` và mọi file Markdown (`.md`), sắp tăng theo đường dẫn. Với từng file nối đường dẫn UTF-8, byte NUL và SHA-256 dạng 32 byte của nội dung. Lấy SHA-256 của toàn bộ chuỗi byte nối tiếp. Thay đổi tài liệu không ảnh hưởng đến dấu này.

**Quy ước nguồn cho cả tám tài liệu.** Theo xác nhận của người phát triển, mã local được cập nhật qua các lần chạy thử. Mô tả hành vi dựa trên đường gọi thực thi và cấu hình trong working tree tại thời điểm khảo sát. Loại toàn bộ tài liệu cũ trong `docs/` và README khỏi nguồn chứng cứ. Khi chú thích khác với điều kiện thực thi, dùng điều kiện thực thi. Mã kiểm thử cho biết kịch bản và kỳ vọng. Kết quả chạy cần bằng chứng riêng gắn với phiên bản và môi trường cụ thể.

## 2. Quy ước chứng cứ và giới hạn

- **Xác minh tĩnh (X)** là khai báo, điều kiện, lệnh gọi hoặc cấu hình nhìn thấy trong bản mã. Khi mô tả hành vi có dẫn nguồn mà không gắn nhãn khác, hiểu theo nghĩa này. “Có đường gọi” chỉ chứng minh có thể đi đến từ entry point hoặc một thao tác được nối trong giao diện.
- **Suy luận (S)** là hệ quả có điều kiện, diễn giải kiến trúc, mức độ quan trọng hoặc đề xuất học và kiểm tra. Cần phân biệt với chủ ý của tác giả.
- **Chưa xác minh (C)** là thông tin thiếu bằng chứng, kết quả cần chạy lại, thiết bị ngoài repository hoặc quyết định nghiệp vụ cần người phát triển xác nhận.
- **Kết quả chạy (K)** ghi nhận build và các ca kiểm thử thực thi trên máy phát triển. Xem [06 · Mục 2](06_THESIS_READINESS.md) để biết phạm vi và môi trường.
- Phase 01 kiểm kê 117 file gồm 61 TypeScript, 30 Python kể cả package marker, 8 Bash, 2 C, 1 header, 1 HTML và 14 file cấu hình, build, dependency cùng file phụ trợ. Khảo sát theo module, entry point, route, class, hàm, trạng thái và quan hệ gọi.
- Git liệt kê riêng 1.000 ảnh mỗi thư mục `dataset/celeba_faces/` và `dataset/lfw_faces/`. Chỉ kiểm kê theo danh mục, chưa xác nhận số người, nhãn hay tính độc lập giữa các tập. Dependency được đối chiếu theo manifest và lockfile. Không đọc nội dung ảnh cá nhân, dữ liệu runtime, cấu hình bí mật hoặc mã dependency bên thứ ba.

## 3. Ranh giới hệ thống

| Tác nhân / môi trường | Hoạt động có đường gọi | Căn cứ |
|---|---|---|
| Giảng viên | Nhận diện, quét thiết bị, xác nhận mượn, trả bằng quét hoặc tích chọn, báo mất/hỏng, nhận kết quả | [KioskUI](../../kiosk/ui/kiosk_app.py), [TransactionsService](../../backend/src/transactions/transactions.service.ts) |
| Cán bộ giảng đường | Thẻ quản lý, xem kho, thêm/sửa/xóa theo điều kiện, xem lịch sử, xử lý thiết bị sự cố | [_enter_manager_mode](../../kiosk/ui/kiosk_app.py), [ManagersService](../../backend/src/managers/managers.service.ts) |
| Người vận hành Web Admin | Đăng ký khuôn mặt, quản lý trạng thái, thiết bị, hủy phiếu, tổng hợp và xuất CSV | [switchTab và các handler](../../web_admin/index.html) |
| Người cài đặt, thử nghiệm | Cấu hình DB, dữ liệu mẫu, đồng bộ Jetson, CLI, simulator, benchmark | [scripts/](../../scripts/), [tools/](../../tools/), [kiosk/tests/](../../kiosk/tests/), [backend/src/database/](../../backend/src/database/) |

**S** — Có thể trình bày đây là hệ thống client–server với xử lý tại biên và ghi nhận ngoại tuyến. Trách nhiệm của phần mềm dừng ở định danh, ghi nhận, đối soát và báo cáo theo dữ liệu đầu vào. **C** — Chưa thấy luồng điều khiển khóa tủ, cảm biến xác nhận món đồ đã được đặt lại, huấn luyện mô hình, đăng nhập và phân quyền riêng theo từng quản trị viên. Tên bảng hay nhãn vai trò chưa chứng minh các chức năng đó.

## 4. Cấu trúc và điểm bắt đầu

| Nhánh thư mục | Nội dung và entry point |
|---|---|
| [kiosk/](../../kiosk/) | Python. [kiosk/main.py](../../kiosk/main.py) gọi `ui.kiosk_app.main`. `ui/` tạo cửa sổ Qt và thread, `ai/` xử lý vector, `core/` điều phối HTTP/SQLite, `iot/` tích hợp đầu đọc, `cli/` và `tests/` là lối chạy riêng. `data/` dành cho dữ liệu cục bộ, xem [.gitignore](../../.gitignore). |
| [kiosk/iot/](../../kiosk/iot/) | C và Python. [kiosk/iot/Makefile](../../kiosk/iot/Makefile) tạo `rfid_reader_c` từ hai file C. [kiosk/iot/src/main.c](../../kiosk/iot/src/main.c) là tiến trình đọc UID liên tục. |
| [backend/](../../backend/) | TypeScript, NestJS, TypeORM. [backend/src/main.ts](../../backend/src/main.ts) khởi tạo [backend/src/app.module.ts](../../backend/src/app.module.ts). `src/database/seed.ts` và `src/data-source.ts` phục vụ khởi tạo dữ liệu và schema. |
| [web_admin/](../../web_admin/) | HTML, CSS, JavaScript trong [web_admin/index.html](../../web_admin/index.html). `window.onload` kiểm tra kết nối và tải dữ liệu. [scripts/open_admin.sh](../../scripts/open_admin.sh) phục vụ thư mục web qua HTTP cổng 8081 và mở trang trên trình duyệt. |
| [scripts/](../../scripts/) và [tools/](../../tools/) | Bash, Python. Cài đặt, khởi động, đồng bộ mã, tiện ích quản lý và benchmark chạy theo lệnh riêng. |
| [dataset/](../../dataset/) | Thư mục ảnh thử nghiệm. Xem cách mã benchmark xử lý ảnh tại [tools/benchmark/test_accuracy.py](../../tools/benchmark/test_accuracy.py) và giới hạn phép đo tại [06](06_THESIS_READINESS.md). |

**Địa chỉ mặc định.** Khi chạy `open_admin.sh`, trình duyệt tải Web Admin qua cổng 8081. Trình duyệt gọi API ở cổng 3002 trên cùng hostname, có thể sửa URL trong giao diện. Kiosk chọn máy chủ theo cấu hình riêng. Xem [02 · Mục 4](02_TECHNOLOGY_STACK.md).

**Môi trường dự kiến theo mã.** Jetson Nano/Linux nối camera USB hoặc CSI, đầu đọc PN532 qua I2C và giao diện cảm ứng. Script hỗ trợ backend cục bộ có điều kiện, còn kiosk cũng nhận URL máy chủ khác. Web Admin chạy ở trình duyệt. Máy backend cần Python và thư mục AI nếu dùng đăng ký ảnh qua web. Vị trí đặt các máy, phiên bản hệ điều hành và cấu hình vật lý thực tế cần xác nhận. Căn cứ tại [scripts/start_kiosk_jetson.sh](../../scripts/start_kiosk_jetson.sh), [kiosk/core/config.py](../../kiosk/core/config.py), [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts).

## 5. Lộ trình đọc

| Tài liệu | Dùng để trả lời |
|---|---|
| [01 · Kiến trúc](01_SYSTEM_ARCHITECTURE.md) | Một lần mượn/trả đi qua những tiến trình và kho dữ liệu nào? |
| [02 · Công nghệ](02_TECHNOLOGY_STACK.md) | Mã thực sự sử dụng thư viện, driver và cấu hình nào? |
| [03 · Bản đồ mã](03_CODEBASE_MAP.md) | Mở file nào, tìm symbol nào và lần theo caller nào? |
| [04 · Chức năng](04_FUNCTIONAL_INVENTORY.md) | Chức năng nào có giao diện, API, CLI hoặc chỉ có trong thử nghiệm? |
| [05 · Kiến thức](05_KNOWLEDGE_MAP.md) | Cần tự giải thích và minh họa được gì khi bảo vệ? |
| [06 · Độ sẵn sàng](06_THESIS_READINESS.md) | Viết được phần nào và còn thiếu bằng chứng nào? |
| [07 · Câu hỏi mở](07_OPEN_QUESTIONS.md) | Những quyết định nào cần người phát triển, đơn vị sử dụng hoặc thực nghiệm xác nhận? |
