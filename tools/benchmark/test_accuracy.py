import os
import cv2
import face_recognition
import time
import argparse

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS_DIR = os.path.join(PROJECT_ROOT, "docs")
os.makedirs(DOCS_DIR, exist_ok=True)

def process_image(img_path):
    frame = cv2.imread(img_path)
    if frame is None:
        return 0, 0.0
        
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    
    t0 = time.time()
    face_locations = face_recognition.face_locations(rgb_frame, model="hog")
    detect_time = time.time() - t0
    
    return len(face_locations), detect_time

def run_test(dataset_dir, report_name="baocao_test_thuattoan.txt", dataset_label="TẬP LFW"):
    if not os.path.isabs(dataset_dir):
        dataset_dir = os.path.join(PROJECT_ROOT, dataset_dir)

    if not os.path.exists(dataset_dir):
        print(f"[ERROR] Không tìm thấy thư mục {dataset_dir}.")
        return None

    images = sorted([f for f in os.listdir(dataset_dir) if f.lower().endswith((".jpg", ".png", ".jpeg"))])
    total_images = len(images)
    if total_images == 0:
        print(f"[ERROR] Thư mục {dataset_dir} không có ảnh nào.")
        return None
        
    print(f"\n[INFO] ==================================================")
    print(f"[INFO] Bắt đầu kiểm thử trên {total_images} ảnh thuộc [{dataset_label}]...")
    print(f"[INFO] Thư mục: {dataset_dir}")
    print(f"[INFO] ==================================================")

    detected_count = 0
    single_face_count = 0
    multi_face_count = 0
    failed_count = 0
    total_detect_time = 0.0
    
    start_time = time.time()

    for i, img_name in enumerate(images):
        img_path = os.path.join(dataset_dir, img_name)
        num_faces, d_time = process_image(img_path)
        total_detect_time += d_time
        
        if num_faces == 1:
            detected_count += 1
            single_face_count += 1
        elif num_faces > 1:
            detected_count += 1
            multi_face_count += 1
        else:
            failed_count += 1
            
        if (i + 1) % 50 == 0 or (i + 1) == total_images:
            print(f"  -> Đã quét {i+1}/{total_images} ảnh (Thành công: {detected_count}, Thất bại: {failed_count})...")

    total_time = time.time() - start_time
    
    # Tính toán kết quả
    detection_rate = (detected_count / total_images) * 100
    single_rate = (single_face_count / total_images) * 100
    multi_rate = (multi_face_count / total_images) * 100
    frr = (failed_count / total_images) * 100
    avg_speed = (total_time / total_images) * 1000
    pure_detect_avg = (total_detect_time / total_images) * 1000
    
    print("\n" + "="*55)
    print(f" BÁO CÁO KẾT QUẢ KIỂM THỬ THUẬT TOÁN [{dataset_label}]")
    print("="*55)
    print(f" - Tổng số ảnh test: {total_images}")
    print(f" - Số ảnh bắt được khuôn mặt (>= 1): {detected_count} ({detection_rate:.2f}%)")
    print(f"   + Chuẩn 1 khuôn mặt: {single_face_count} ({single_rate:.2f}%)")
    print(f"   + Phát hiện nhiều mặt (>1): {multi_face_count} ({multi_rate:.2f}%)")
    print(f" - Số ảnh quét thất bại (Không thấy mặt): {failed_count} ({frr:.2f}%)")
    print(f" - Tỉ lệ từ chối sai (FRR - False Rejection Rate): {frr:.2f}%")
    print(f" - Tổng thời gian chạy: {total_time:.2f} giây")
    print(f" - Tốc độ trung bình toàn bộ (gồm I/O): {avg_speed:.2f} ms/ảnh")
    print(f" - Tốc độ HOG Detector thuần: {pure_detect_avg:.2f} ms/ảnh")
    print("="*55)

    # Ghi file báo cáo
    report_path = os.path.join(DOCS_DIR, os.path.basename(report_name))
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("="*55 + "\n")
        f.write(f" BÁO CÁO KẾT QUẢ KIỂM THỬ THUẬT TOÁN ({dataset_label})\n")
        f.write("="*55 + "\n")
        f.write(f" - Tổng số ảnh test: {total_images}\n")
        f.write(f" - Số ảnh bắt được khuôn mặt (>= 1): {detected_count} ({detection_rate:.2f}%)\n")
        f.write(f"   + Chuẩn 1 khuôn mặt: {single_face_count} ({single_rate:.2f}%)\n")
        f.write(f"   + Phát hiện nhiều mặt (>1): {multi_face_count} ({multi_rate:.2f}%)\n")
        f.write(f" - Số ảnh quét thất bại (Không thấy mặt): {failed_count} ({frr:.2f}%)\n")
        f.write(f" - Tỉ lệ từ chối sai (FRR - False Rejection Rate): {frr:.2f}%\n")
        f.write(f" - Tổng thời gian chạy: {total_time:.2f} giây\n")
        f.write(f" - Tốc độ trung bình toàn bộ (gồm I/O): {avg_speed:.2f} ms/ảnh\n")
        f.write(f" - Tốc độ HOG Detector thuần: {pure_detect_avg:.2f} ms/ảnh\n")
        f.write("="*55 + "\n")

    print(f"\n[INFO] Đã xuất báo cáo ra file: {report_path}")
    
    return {
        "total": total_images,
        "rate": detection_rate,
        "single": single_face_count,
        "multi": multi_face_count,
        "failed": failed_count,
        "frr": frr,
        "total_time": total_time,
        "avg_speed": avg_speed,
        "detect_speed": pure_detect_avg
    }

def main():
    parser = argparse.ArgumentParser(description="Kiểm thử thuật toán AI Face Detection trên Jetson Nano")
    parser.add_argument("--dataset", type=str, default="dataset/celeba_faces", help="Thư mục dataset (mặc định: dataset/celeba_faces)")
    parser.add_argument("--label", type=str, default="TẬP CELEBA", help="Tên nhãn dataset")
    parser.add_argument("--out", type=str, default="baocao_test_celeba.txt", help="Tên file báo cáo xuất ra")
    parser.add_argument("--all", action="store_true", help="Chạy kiểm thử cả 2 tập LFW và CelebA để so sánh đối chiếu")
    args = parser.parse_args()

    if args.all:
        res_lfw = run_test("dataset/lfw_faces", "baocao_test_thuattoan.txt", "TẬP LFW (CHUẨN CHÂN DUNG)")
        res_celeba = run_test("dataset/celeba_faces", "baocao_test_celeba.txt", "TẬP CELEBA (GÓC NGHIÊNG, ĐA DẠNG)")
        
        if res_lfw and res_celeba:
            compare_file = os.path.join(DOCS_DIR, "baocao_so_sanh_doi_chieu.txt")
            with open(compare_file, "w", encoding="utf-8") as f:
                f.write("="*65 + "\n")
                f.write(" BẢNG SO SÁNH HIỆU NĂNG THUẬT TOÁN HOG TRÊN JETSON NANO\n")
                f.write("="*65 + "\n")
                f.write(f"{'Chỉ số đánh giá':<35} | {'Tập LFW':<12} | {'Tập CelebA':<12}\n")
                f.write("-"*65 + "\n")
                f.write(f"{'Tổng số ảnh':<35} | {res_lfw['total']:<12} | {res_celeba['total']:<12}\n")
                f.write(f"{'Tỉ lệ phát hiện (Detection Rate)':<35} | {res_lfw['rate']:.2f}%{'':<6} | {res_celeba['rate']:.2f}%{'':<6}\n")
                f.write(f"{'Tỉ lệ từ chối sai (FRR)':<35} | {res_lfw['frr']:.2f}%{'':<6} | {res_celeba['frr']:.2f}%{'':<6}\n")
                f.write(f"{'Phát hiện đúng 1 mặt (Single Face)':<35} | {res_lfw['single']:<12} | {res_celeba['single']:<12}\n")
                f.write(f"{'Bị lọt nhiều mặt (Multi Face)':<35} | {res_lfw['multi']:<12} | {res_celeba['multi']:<12}\n")
                f.write(f"{'Tốc độ trung bình (ms/ảnh)':<35} | {res_lfw['avg_speed']:.2f} ms{'':<3} | {res_celeba['avg_speed']:.2f} ms{'':<3}\n")
                f.write("="*65 + "\n")
            print(f"\n[SUCCESS] Đã tạo bảng so sánh tổng hợp tại: {compare_file}")
    else:
        run_test(args.dataset, args.out, args.label)

if __name__ == '__main__':
    main()
