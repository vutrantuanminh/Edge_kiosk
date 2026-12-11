import cv2
import time
import sys

def test_camera():
    print("[INFO] Đang thử kết nối với Camera (/dev/video0)...")
    
    # Mở camera mặc định
    cap = cv2.VideoCapture(0)
    
    if not cap.isOpened():
        print("[ERROR] Không thể mở camera! Vui lòng kiểm tra lại cáp USB.")
        sys.exit(1)
        
    print("[INFO] Camera đã mở thành công.")
    print("[INFO] Đang bỏ qua 5 frame đầu tiên để camera lấy sáng (Auto-Exposure)...")
    
    for _ in range(5):
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Không thể đọc dữ liệu từ camera.")
            sys.exit(1)
        time.sleep(0.1)
            
    # Chụp và lưu lại frame cuối cùng
    output_file = "test_frame.jpg"
    cv2.imwrite(output_file, frame)
    print(f"[SUCCESS] Đã lưu hình ảnh chụp thử vào: {output_file}")
    print(f"[INFO] Độ phân giải ảnh: {frame.shape[1]}x{frame.shape[0]}")
    
    # Giải phóng camera
    cap.release()

if __name__ == "__main__":
    test_camera()
