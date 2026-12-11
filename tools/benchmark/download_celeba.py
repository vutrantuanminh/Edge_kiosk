import os
import sys
from datasets import load_dataset
from PIL import Image

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def download_celeba():
    out_dir = os.path.join(PROJECT_ROOT, "dataset", "celeba_faces")
    os.makedirs(out_dir, exist_ok=True)
    
    total_to_download = 1000
    
    # Check if already downloaded
    existing = [f for f in os.listdir(out_dir) if f.endswith(".jpg")]
    if len(existing) >= total_to_download:
        print(f"[INFO] Đã có đủ {len(existing)} ảnh trong {out_dir}.")
        return

    print(f"[INFO] Đang tải tập dữ liệu CelebA (CelebFaces Attributes) từ HuggingFace...")
    try:
        ds = load_dataset("nielsr/CelebA-faces", split="train", streaming=True)
    except Exception as e:
        print(f"[ERROR] Không thể kết nối tải CelebA: {e}")
        return

    print(f"[INFO] Bắt đầu lưu {total_to_download} ảnh vào thư mục '{out_dir}'...")
    count = 0
    for item in ds:
        if count >= total_to_download:
            break
        img = item['image']
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        img.save(os.path.join(out_dir, f"celeba_{count:04d}.jpg"))
        count += 1
        if count % 100 == 0:
            print(f"  -> Đã lưu {count}/{total_to_download} ảnh...")
            
    print(f"[SUCCESS] Hoàn tất lưu {count} ảnh vào {out_dir}!")

if __name__ == '__main__':
    download_celeba()
