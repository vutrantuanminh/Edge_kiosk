# Kiểm tra Edge Kiosk ngày 28/12/2026

Bản đối chiếu là `713105c` trên `refactor/restructure-kiosk`. Các thay đổi trong bản kiểm tra đang ở máy local. Có thể dùng để chuẩn bị demo với dữ liệu mẫu. Cần chạy thử trên Jetson trước khi chốt demo và xử lý các vấn đề về quyền truy cập, đồng bộ và dữ liệu khuôn mặt trước khi vận hành thật.

## 1. Kết quả đã kiểm chứng

| Phạm vi | Kết quả |
|---|---|
| Backend | Build, Oxlint, TypeScript với kiểm tra biến và tham số thừa, 42 unit test đạt. |
| PostgreSQL | Migration khởi tạo chạy được trên DB trống. Hai bài E2E đạt với production và `TYPEORM_SYNCHRONIZE=false`. Hai lượt mượn đồng thời của cùng giáo viên chỉ tạo một phiếu. Gửi lại lệnh trả cho cùng mã trả về cùng phiếu. |
| SQLite và HTTP | 6 unit test đạt. Kiosk mất kết nối, mượn rồi trả, kết nối lại và đồng bộ 2 lệnh. Kết quả có 0 pending, 0 conflict, 1 phiếu hoàn thành. Gửi lại cả hai lệnh vẫn nhận phiếu cũ. API trả 401 khi thiếu khóa. |
| PyQt | Chạy simulator không màn hình, chọn đúng chế độ mượn và trả. Thử trả 3 món với kết quả returned, damaged, missing. |
| AI | Dùng vector giả kiểm tra lưu NPZ, đọc lại, xóa và nạp danh sách rỗng. |
| Web Admin | Chạy JavaScript với DOM giả, kiểm tra header API, giữ Content-Type và xử lý ô CSV có công thức. |
| IoT và script | Driver PN532 biên dịch trên máy hiện tại. Kiểm tra cú pháp 30 file Python và các script Bash. |

Máy kiểm tra thiếu camera và I2C. Chưa đo độ chính xác khuôn mặt, độ trễ Jetson, độ ổn định PN532, thao tác cảm ứng, trình duyệt thật hoặc triển khai SSH. PostgreSQL dùng dữ liệu giả và đã dừng sau kiểm tra.

## 2. Những thay đổi ảnh hưởng vận hành

- Mượn khóa hàng giáo viên và khóa thiết bị theo thứ tự cố định. Trả và hủy khóa phiếu. Kiosk gửi `borrowRef` để tránh áp dụng lệnh trả cũ lên phiếu mới. Yêu cầu trả phải có ít nhất một món thuộc phiếu, mỗi món chỉ có một kết quả. Món bỏ sót vẫn chuyển sang mất sau khi xác nhận trả thiếu.
- Giáo viên có lịch sử được khóa khi yêu cầu xóa. Web Admin có nút mở khóa. Thiết bị đã có giao dịch hoặc sự cố bị chặn xóa. Có thể dùng trạng thái bảo trì để tạm ngừng sử dụng. Sửa thiết bị và cập nhật sự cố cùng nằm trong một giao dịch.
- Kiosk chỉ tải 100 giao dịch mới nhất. Lỗi mạng, HTTP 408, 429, 5xx và lỗi xác thực khi gửi hàng đợi được giữ lại để thử lại. Dữ liệu hàng đợi lỗi được ghi nhận xung đột.
- Kiosk kiểm tra tài khoản sau nhận diện. Thẻ quản lý phải còn hiệu lực và đúng giảng đường. Phím giả lập yêu cầu `KIOSK_DEMO_KEYS=1` hoặc simulator. Simulator dùng thư mục tạm cho dữ liệu khuôn mặt.
- Web Admin, CLI và công cụ thẻ quản lý hỗ trợ khóa API. Đồng bộ Jetson bỏ qua `.env`, dừng khi lỗi truyền và gửi cả Web Admin. Startup dùng khóa tiến trình thay cho dừng cưỡng bức, yêu cầu quyền I2C phù hợp.
- Bỏ endpoint Hello World, mã và import thừa, sửa test, cấu hình migration và kiểm tra sức khỏe. Bài test HTTP cần bật `--live` và giữ lại dữ liệu thử nghiệm để bảo toàn lịch sử.

## 3. Vấn đề còn hiện hữu

| Ưu tiên | Vấn đề và cách xử lý |
|---|---|
| Trước demo | Mặc định kiosk dùng D9, seed tạo GDA, GDB, GDC. Chọn mã có thật, gán đúng thiết bị và thẻ quản lý. Giáo viên mẫu cần được đăng ký khuôn mặt. |
| Trước demo | Web Admin dùng localhost mặc định. Đặt URL đúng máy, cấu hình CORS theo origin thực tế, kiểm tra ảnh và webcam trên trình duyệt. Nếu dùng webcam từ máy khác, phục vụ giao diện qua HTTPS. |
| Trước demo | Jetson cần đúng Python, thư viện AI, I2C, màn hình và quyền truy cập. Kiểm tra driver C trên ARM, đường dẫn Python và cấu hình backend. Script khởi động có thể chạy backend dev khi chưa đặt URL. |
| Trước vận hành | API key dùng chung cho cả quản trị và kiosk. Cần xác thực theo người dùng, phân quyền theo chức năng và giảng đường, tách quyền truy cập vector và ảnh chân dung, dùng HTTPS, khóa API riêng từng thiết bị. |
| Trước vận hành | Kiosk offline vẫn dựa trên cache cũ. Hai kiosk mất mạng có thể cùng nhận một thiết bị. Cần giới hạn quyền offline, đặt thời hạn cache và xây dựng màn hình đối soát conflict. Hiện lỗi nghiệp vụ được ghi lại rồi hàng đợi tiếp tục. |
| Trước vận hành | Phiếu cũ hoặc trả khi cache thiếu phiếu có thể thiếu `borrowRef`. Khi nâng cấp, xử lý hàng đợi cũ trước. Cần bắt buộc mã phiếu sau khi mọi client đã nâng cấp. Việc làm mới cache qua nhiều API còn có thể lệch thời điểm với giao dịch mới. |
| Trước vận hành | Khóa tài khoản và kiểm tra lượt mượn còn là các bước riêng. Nên khóa hàng giáo viên trong cùng giao dịch, thêm unique index có điều kiện cho một phiếu active mỗi giáo viên sau khi kiểm tra dữ liệu trùng. |
| Trước vận hành | AI ghi file và PostgreSQL ghi hồ sơ qua hai bước. Nếu DB lỗi sau khi ghi file, có thể còn vector mồ côi. Nên có cơ chế bù lỗi, khóa ghi giữa các tiến trình và kiểm tra tính toàn vẹn NPZ. Cần kiểm tra mở khóa, đổi mã giáo viên và đăng ký đồng thời. |
| Trước vận hành | Mã giáo viên dùng trong tên file. Mã có dấu gạch dưới dễ bị tách nhầm khi phục hồi và xóa theo tiền tố. Nên chuyển sang tên file theo UUID và ánh xạ chính xác từng bản ghi. |
| Trước vận hành | Mô hình nhận diện chưa kiểm tra chống giả mạo. Ngưỡng mặc định 0.42 cần đo trên camera thật. Dữ liệu CelebA/LFW trong repo chỉ dùng benchmark. Tách vector thử nghiệm khỏi dữ liệu thật. |
| Trước vận hành | Cho phép tích chọn trả bằng tay. Quét thiếu có thể chuyển thiết bị sang mất. Cần xác nhận quy tắc với đơn vị vận hành và lưu người xác nhận, thời điểm, nguồn RFID hoặc thao tác tay. |
| Cải thiện | Web Admin còn tải toàn bộ giao dịch để báo cáo và xuất CSV. Nên phân trang, lọc theo tòa và thời gian, tính thống kê bằng SQL. Lịch sử dùng tên hiện tại của thiết bị và giảng viên, nên lưu thông tin tại thời điểm giao dịch nếu cần truy vết. |
| Cải thiện | Ngưỡng quá hạn lưu trong trình duyệt, dễ khác nhau giữa máy. Nên đưa lên server. Nhiều thao tác mạng của kiosk vẫn chạy trên luồng giao diện, nên đo độ trễ và chuyển công việc chậm sang worker. |
| Cải thiện | Một số ngoại lệ phần cứng bị bỏ qua. Nên ghi log có mã lỗi, tránh ghi mã thẻ và dữ liệu sinh trắc học. Kiểm tra cảnh báo pg về truy vấn đồng thời trên một client trước khi nâng phiên bản. |

## 4. Trình tự chốt demo trong ngày

1. Sao lưu PostgreSQL, SQLite và thư mục `kiosk/data/teachers`. Dùng DB trống riêng cho demo nếu có thể. Migration khởi tạo chỉ dành cho DB trống. Với DB cũ, kiểm tra schema và dữ liệu trước khi lập kế hoạch nâng cấp.
2. Cấu hình backend, Jetson và Web Admin theo README. Kiểm tra `/api/health`, khóa API, mã tòa và thẻ quản lý. Chạy `npm run build`, `npm test`, `npm run lint` và `npm run test:e2e` trên DB thử nghiệm. Chạy `python3 kiosk/tests/test_offline_sync.py` để kiểm tra offline.
3. Đăng ký một giảng viên, thử mặt đúng và mặt lạ. Kiểm tra khóa và mở khóa tài khoản. Quẹt thẻ quản lý đúng tòa, sai tòa và đã khóa. Kiểm tra thẻ thiết bị lặp, thẻ lạ và thiết bị đang mượn.
4. Mượn 3 món, trả đủ, rồi thử trả một món, báo hỏng một món, bỏ sót một món. Đối chiếu Web Admin, trạng thái thiết bị, phiếu và lịch sử sự cố. Thử hủy một phiếu đang mở.
5. Ngắt mạng sau khi cache đã cập nhật. Mượn, trả, khởi động lại kiosk rồi nối mạng. Xác nhận hàng đợi về 0, mỗi phiếu chỉ xuất hiện một lần và không có conflict. Thử thêm một xung đột có chủ đích trên dữ liệu mẫu để biết cách xử lý.
6. Chạy liên tục trên Jetson, kiểm tra cảm ứng và độ trễ khi mạng chậm. Chỉ đánh dấu bản demo sau khi luồng chính đạt và dữ liệu khớp giữa kiosk, Web Admin và PostgreSQL.
