# HỆ THỐNG KIOSK THÔNG MINH MƯỢN TRẢ THIẾT BỊ GIẢNG ĐƯỜNG (EDGE AI & IoT)

Hệ thống quản lý mượn/trả thiết bị giảng dạy thông minh ứng dụng **Edge AI (Face Recognition)** và **IoT (RFID PN532)** trên nền tảng **Jetson Nano**, kết nối với máy chủ quản lý **NestJS & PostgreSQL**.

---

## 📂 Cấu trúc Thư mục Dự án

```
datn/
├── backend/                  # Máy chủ REST API NestJS + TypeORM + PostgreSQL
│   ├── src/
│   │   ├── admins/           # Quản trị viên kỹ thuật (admin1, admin2) - Không FK
│   │   ├── lecture-halls/    # Giảng đường lưu trữ (GDA, GDB, GDC)
│   │   ├── managers/         # Cán bộ quản lý tại từng giảng đường (CB001, CB002, CB003)
│   │   ├── teachers/         # Danh mục giáo viên mượn thiết bị
│   │   ├── equipments/       # Danh mục thiết bị lưu trữ cố định theo giảng đường
│   │   └── transactions/     # Giao dịch mượn/trả & đối soát thiết bị
│   └── ...
│
├── kiosk/                    # Ứng dụng Kiosk chạy tại biên (Jetson Nano)
│   ├── ui_module/
│   │   └── kiosk_app.py      # Giao diện chính Kiosk (PyQt5 + Camera + RFID)
│   ├── ai_module/src/
│   │   ├── face_engine.py    # Engine nhận diện khuôn mặt ResNet 128D & tìm kiếm ma trận
│   │   ├── enroll_teacher.py # Chụp & đăng ký vector khuôn mặt giáo viên mới
│   │   ├── extract_celeba_db.py # Trích xuất 1000 vector CelebA vào cơ sở dữ liệu
│   │   ├── test_camera.py    # Kiểm tra phần cứng camera
│   │   └── test_celeba_match.py # Kiểm tra đối soát khuôn mặt trên Jetson
│   ├── iot_core/
│   │   ├── bin/rfid_reader_c # Binary C driver đọc thẻ RFID PN532 qua I2C
│   │   ├── src/main.c        # Mã nguồn C tầng thấp giao tiếp phần cứng I2C
│   │   ├── src/pn532_i2c.c   # Thư viện giao tiếp PN532
│   │   └── src/rfid_service.py # Dịch vụ đọc thẻ Python + chống đọc lặp (Debounce)
│   ├── data/teachers/        # Cơ sở dữ liệu vector khuôn mặt (teachers_db.npz)
│   ├── api_client.py         # Client gọi REST API Backend
│   ├── config.py             # Cấu hình tập trung (IP Backend, Camera, Ngưỡng AI)
│   ├── scan_face_teacher.py  # Công cụ quét khuôn mặt giáo viên phục vụ quản trị
│   └── scan_rfid_equipment.py# Công cụ quét mã thẻ RFID thiết bị phục vụ quản trị
│
├── web_admin/                # Giao diện quản trị Web (Dashboard, thêm giáo viên/thiết bị)
│   └── index.html
│
├── dataset/                  # Tập dữ liệu ảnh kiểm thử (CelebA, LFW)
│   ├── celeba_faces/         # 1000 ảnh khuôn mặt CelebA
│   └── lfw_faces/            # 1000 ảnh khuôn mặt LFW
│
├── docs/                     # Tài liệu & Báo cáo đề tài
│   ├── demo.txt              # Kế hoạch triển khai dự án
│   ├── tuan2.txt             # Dàn ý báo cáo module nhận diện khuôn mặt
│   ├── baocao_test_celeba.txt# Báo cáo độ chính xác thuật toán trên tập CelebA
│   └── baocao_test_thuattoan.txt # Báo cáo độ chính xác trên tập LFW
│
├── tools/                    # Công cụ hỗ trợ & Benchmark kiểm thử
│   ├── test_accuracy.py      # Benchmark đo độ chính xác và tốc độ nhận diện
│   ├── download_celeba.py    # Script tải tập ảnh CelebA từ Hugging Face
│   └── download_lfw.py       # Script tải tập ảnh LFW từ Hugging Face
│
├── manage_teachers.sh        # Quản lý giáo viên (Thêm, sửa, xóa, quét mặt) qua Terminal
├── manage_equipments.sh      # Quản lý thiết bị (Thêm, gán mã RFID) qua Terminal
├── open_admin.sh             # Mở trang Web Admin trên trình duyệt
├── start_kiosk_jetson.sh     # Script khởi chạy Kiosk trực tiếp trên Jetson Nano
└── sync_and_run.sh           # Script đồng bộ mã nguồn sang Jetson Nano qua SSH
```

---

## 🚀 Hướng Dẫn Vận Hành

### 1. Khởi động Máy chủ Backend (Laptop / Server)
```bash
cd backend
npm run build
npm run start:prod
# Hoặc chạy chế độ dev: npm run start:dev
```
*API mặc định chạy tại: `http://0.0.0.0:3000/api`.*

### 2. Khởi chạy Giao diện Kiosk trên Jetson Nano
Chạy trực tiếp trên Jetson Nano:
```bash
./start_kiosk_jetson.sh
```

Hoặc đồng bộ mã nguồn từ máy tính sang Jetson và kích hoạt:
```bash
./sync_and_run.sh "./start_kiosk_jetson.sh"
```

### 3. Quản lý Dữ liệu
- **Giao diện Web Admin:** Chạy `./open_admin.sh` để mở Dashboard trên trình duyệt.
- **Quản lý Giáo viên (Terminal):** `./manage_teachers.sh`
- **Quản lý Thiết bị (Terminal):** `./manage_equipments.sh`

