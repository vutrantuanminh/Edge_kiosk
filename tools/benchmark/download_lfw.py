import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Try to import datasets, handle missing gracefully
try:
    from datasets import load_dataset
except ImportError:
    print("[ERROR] Thư viện datasets chưa được cài đặt. Đang cố gắng cài đặt...")
    os.system(f"{sys.executable} -m pip install datasets pillow tqdm --break-system-packages")
    from datasets import load_dataset

from PIL import Image

def download_images():
    print("[INFO] Đang kết nối tới HuggingFace để tải dataset Labeled Faces in the Wild (LFW)...")
    try:
        # Load the LFW dataset from Hugging Face
        dataset = load_dataset("bitmind/lfw", split="train")
    except Exception as e:
        print(f"[ERROR] Không thể tải dataset: {e}")
        return

    # Create destination directory
    out_dir = os.path.join(PROJECT_ROOT, "dataset", "lfw_faces")
    os.makedirs(out_dir, exist_ok=True)
    
    total_to_download = 1000
    
    # Check if already downloaded
    existing = [f for f in os.listdir(out_dir) if f.endswith(".jpg")]
    if len(existing) >= total_to_download:
        print(f"[INFO] Đã có đủ {len(existing)} ảnh trong {out_dir}.")
        return

    print(f"[INFO] Bắt đầu lưu {total_to_download} ảnh vào thư mục '{out_dir}'...")
    count = 0
    for item in dataset:
        if count >= total_to_download:
            break
        img = item['image']
        # Convert image to RGB if necessary (e.g. Grayscale or RGBA)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        img.save(os.path.join(out_dir, f"face_{count:04d}.jpg"))
        count += 1
        if count % 100 == 0:
            print(f"  -> Đã lưu {count}/{total_to_download} ảnh...")
            
    print(f"[SUCCESS] Hoàn tất lưu {count} ảnh vào {out_dir}!")

if __name__ == '__main__':
    download_images()
