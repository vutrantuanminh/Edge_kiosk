# HỆ THỐNG KIOSK THÔNG MINH MƯỢN TRẢ THIẾT BỊ GIẢNG ĐƯỜNG (EDGE AI & IoT)

Hệ thống quản lý mượn/trả thiết bị giảng dạy thông minh ứng dụng **Edge AI (Face Recognition)** và **IoT (RFID PN532)** trên nền tảng **Jetson Nano**, kết nối với máy chủ quản lý **NestJS & PostgreSQL**.

---

## 📂 Cấu trúc Thư mục Dự án

```
Edge_kiosk/
├── backend/                          # Máy chủ REST API NestJS + TypeORM + PostgreSQL
│   ├── src/
│   │   ├── admins/                   # Quản trị viên kỹ thuật (admin1, admin2)
│   │   ├── super-managers/           # Quản lý tổng hệ thống Web Admin
│   │   ├── lecture-halls/            # Giảng đường lưu trữ (GDA, GDB, GDC, D9, B1...)
│   │   ├── managers/                 # Cán bộ quản lý / Master Key tại từng giảng đường
│   │   ├── teachers/                 # Danh mục giáo viên & đăng ký khuôn mặt
│   │   ├── equipments/               # Danh mục thiết bị gắn thẻ RFID theo giảng đường
│   │   └── transactions/             # Giao dịch mượn/trả & đối soát thiết bị
│   └── ...
│
├── kiosk/                            # Ứng dụng Kiosk chạy tại biên (Jetson Nano)
│   ├── main.py                       # Entry point khởi chạy giao diện Kiosk
│   ├── core/                         # Dịch vụ lõi: cấu hình, API client, SQLite WAL & SyncWorker
│   │   ├── config.py                 # Cấu hình tập trung (IP Backend, Camera, Ngưỡng AI, RFID)
│   │   ├── api_client.py             # Client gọi REST API Backend
│   │   ├── offline_store.py          # Bộ đệm Offline SQLite WAL + Outbox Sync Queue
│   │   └── data_manager.py           # Điều phối Offline-First & tiến trình đồng bộ nền FIFO
│   ├── ai/                           # Module Edge AI nhận diện khuôn mặt
│   │   ├── face_engine.py            # Engine ResNet 128D & tìm kiếm ma trận NumPy
│   │   ├── enroll_from_image.py      # Trích xuất vector từ ảnh (gọi từ Backend Web Admin)
│   │   └── remove_teacher_embedding.py # Gỡ bỏ vector giáo viên khỏi teachers_db.npz
│   ├── iot/                          # Module IoT đọc thẻ RFID PN532 qua I2C
│   │   ├── Makefile                  # Build driver C cho Jetson Nano / Linux
│   │   ├── include/pn532_i2c.h       # Header giao tiếp PN532 I2C
│   │   ├── src/                      # Mã nguồn C tầng thấp (main.c, pn532_i2c.c)
│   │   └── rfid_service.py           # Dịch vụ đọc thẻ Python + Debounce + Fallback giả lập
│   ├── ui/                           # Giao diện cảm ứng PyQt5
│   │   └── kiosk_app.py              # Màn hình Kiosk chính (Camera + RFID song song)
│   ├── cli/                          # Công cụ terminal cho quản trị viên
│   │   ├── scan_face_teacher.py      # Quét khuôn mặt giáo viên qua webcam
│   │   └── scan_rfid_equipment.py    # Quét mã thẻ RFID cho thiết bị mới
│   ├── data/                         # Dữ liệu runtime (SQLite DB, teachers_db.npz)
│   │   └── teachers/                 # Vector khuôn mặt giáo viên
│   └── tests/                        # Kiểm thử Kiosk
│       ├── test_offline_sync.py      # Unit test & Live E2E cho OfflineStore + SyncWorker
│       ├── test_camera.py            # Kiểm tra phần cứng camera
│       └── test_celeba_match.py      # Kiểm tra đối soát khuôn mặt trên Jetson
│
├── web_admin/                        # Giao diện quản trị Web
│   └── index.html
│
├── scripts/                          # Toàn bộ shell script vận hành & quản trị
│   ├── start_kiosk_jetson.sh         # Khởi chạy Kiosk trực tiếp trên Jetson Nano
│   ├── sync_and_run.sh               # Đồng bộ mã nguồn sang Jetson Nano qua SSH
│   ├── open_admin.sh                 # Mở trang Web Admin trên trình duyệt
│   ├── manage_teachers.sh            # Quản lý giáo viên (CRUD + quét mặt) qua Terminal
│   ├── manage_equipments.sh          # Quản lý thiết bị (CRUD + quét RFID) qua Terminal
│   ├── set_master_key.sh             # Gán/xem/xóa thẻ Master Key cho tòa nhà
│   └── scan_master_key.sh            # Quét trực tiếp thẻ PN532 để gán Master Key
│
├── tools/                            # Công cụ Python hỗ trợ quản trị & benchmark
│   ├── admin/
│   │   ├── set_master_key.py         # Logic cài đặt Master Key theo giảng đường
│   │   └── scan_master_key.py        # Quét thẻ PN532 gán Master Key
│   └── benchmark/                    # Công cụ tải dataset & đo độ chính xác AI
│       ├── test_accuracy.py          # Benchmark tốc độ & độ chính xác phát hiện mặt
│       ├── download_celeba.py        # Tải tập ảnh CelebA từ Hugging Face
│       ├── download_lfw.py           # Tải tập ảnh LFW từ Hugging Face
│       ├── extract_celeba_db.py      # Trích xuất vector CelebA vào DB
│       └── clean_and_rebuild_real_db.py # Tái tạo teachers_db.npz từ CelebA + DB
│
├── dataset/                          # Tập dữ liệu ảnh kiểm thử (CelebA, LFW)
│   ├── celeba_faces/                 # 1000 ảnh khuôn mặt CelebA
│   └── lfw_faces/                    # 1000 ảnh khuôn mặt LFW
│
└── docs/                             # Tài liệu & Báo cáo đề tài
    ├── demo.txt                      # Kế hoạch triển khai dự án
    ├── tuan2.txt                     # Dàn ý báo cáo module nhận diện khuôn mặt
    ├── baocao_test_celeba.txt        # Báo cáo độ chính xác thuật toán trên tập CelebA
    └── baocao_test_thuattoan.txt     # Báo cáo độ chính xác trên tập LFW
```

---

## 🚀 Hướng Dẫn Vận Hành

### 1. Khởi động Máy chủ Backend (Laptop / Server)
```bash
cd backend
npm ci
# Tạo .env từ .env.example và điền thông tin PostgreSQL, KIOSK_API_KEY, CORS_ORIGIN.
# Với cơ sở dữ liệu trống, chạy migration trước khi khởi động production.
npm run migration:run
NODE_ENV=production npm run start:prod
# Hoặc chạy chế độ dev: npm run start:dev
```
*API mặc định chạy tại: `http://0.0.0.0:3002/api`.*

Với cơ sở dữ liệu đã có bảng, sao lưu và đối chiếu schema trước khi áp dụng migration. Migration khởi tạo chỉ dành cho cơ sở dữ liệu trống. Chạy `npm run seed` trên cơ sở dữ liệu demo nếu cần dữ liệu mẫu.

Đặt `KIOSK_BACKEND_URL`, `KIOSK_API_KEY` và `KIOSK_HALL_CODE` trên Jetson. Mã mặc định là `D9`, còn dữ liệu seed có `GDA`, `GDB`, `GDC`. Với Web Admin, nhập khóa trong ô **Khóa API** và bấm **Kiểm tra**. Các phím giả lập chỉ bật trong simulator hoặc khi đặt `KIOSK_DEMO_KEYS=1`.

### 2. Khởi chạy Giao diện Kiosk trên Jetson Nano
Chạy trực tiếp trên Jetson Nano:
```bash
./scripts/start_kiosk_jetson.sh
```

Hoặc đồng bộ mã nguồn từ máy tính sang Jetson và kích hoạt:
```bash
./scripts/sync_and_run.sh "./scripts/start_kiosk_jetson.sh"
```

### 3. Quản lý Dữ liệu & Master Key
- **Giao diện Web Admin:** `./scripts/open_admin.sh`
- **Quản lý Giáo viên (Terminal):** `./scripts/manage_teachers.sh`
- **Quản lý Thiết bị (Terminal):** `./scripts/manage_equipments.sh`
- **Cài đặt / Quét Master Key:** `./scripts/set_master_key.sh` hoặc `./scripts/scan_master_key.sh`

### 4. Kiểm thử Offline & Đồng bộ Kiosk
```bash
python3 kiosk/tests/test_offline_sync.py
# Chỉ chạy trên backend thử nghiệm riêng có ít nhất một giảng đường.
# Bài kiểm tra giữ lại giao dịch, thiết bị và giáo viên mẫu trong DB.
python3 kiosk/tests/test_offline_sync.py --live
```

Trên Jetson, để giữ địa chỉ API sau khi khởi động lại, đặt biến trong
`~/.config/edge-kiosk/runtime.env`. Ví dụ với backend thử trên laptop:

```sh
KIOSK_BACKEND_URL=http://192.168.1.3:3002/api
```

Script khởi chạy sẽ đọc file này và biên dịch driver RFID trước khi mở giao diện.
