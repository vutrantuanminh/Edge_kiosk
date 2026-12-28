/**
 * @file main.c
 * @brief Chương trình kiểm thử độc lập Module RFID PN532 (ngôn ngữ C thuần)
 * @author DATN Kiosk Project
 */

#include "pn532_i2c.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <time.h>

static volatile bool keep_running = true;

static void sigint_handler(int sig) {
    (void)sig;
    keep_running = false;
}

static double get_time_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

int main(int argc, char *argv[]) {
    setvbuf(stdout, NULL, _IONBF, 0);
    bool once = argc > 1 && strcmp(argv[1], "--once") == 0;
    int device_arg = once ? 2 : 1;
    const char *i2c_dev = argc > device_arg ? argv[device_arg] : PN532_I2C_DEFAULT_DEVICE;
    
    printf("==================================================\n");
    printf("  MODULE RFID PN532 (NGÔN NGỮ C THUẦN / LINUX I2C)\n");
    printf("==================================================\n");
    printf("-> Đang mở cổng I2C: %s (Địa chỉ: 0x%02X)...\n", i2c_dev, PN532_I2C_DEFAULT_ADDR);
    
    pn532_t nfc;
    if (pn532_init(&nfc, i2c_dev, PN532_I2C_DEFAULT_ADDR) < 0) {
        fprintf(stderr, "❌ Lỗi: Không thể khởi tạo I2C. Kiểm tra quyền sudo hoặc đường dẫn I2C!\n");
        return 1;
    }
    
    // Đọc thông tin Firmware Version
    uint8_t ic, ver, rev, support;
    if (pn532_get_firmware_version(&nfc, &ic, &ver, &rev, &support) < 0) {
        fprintf(stderr, "❌ Lỗi: Không nhận diện được chip PN532 qua I2C. Kiểm tra dây nối và DIP switch!\n");
        pn532_close(&nfc);
        return 1;
    }
    
    printf("✅ Kết nối phần cứng PN532 thành công!\n");
    printf("   Chip IC: 0x%02X (PN532)\n", ic);
    printf("   Firmware: v%d.%d (Support: 0x%02X)\n", ver, rev, support);
    
    // Cấu hình SAM
    if (pn532_sam_config(&nfc) < 0) {
        fprintf(stderr, "⚠️ Cảnh báo: Lỗi cấu hình SAM!\n");
    } else {
        printf("✅ Cấu hình SAM (Security Access Module) thành công.\n");
    }
    
    signal(SIGINT, sigint_handler);
    
    printf("\n👉 Đang chờ quét thẻ RFID (quẹt thẻ vào anten, bấm Ctrl+C để thoát)...\n");
    
    uint8_t last_uid[16] = {0};
    uint8_t last_uid_len = 0;
    double last_scan_time = 0;
    
    while (keep_running) {
        uint8_t uid[16];
        uint8_t uid_len = 0;
        
        // Quét thẻ thụ động với timeout 500ms
        int res = pn532_read_passive_target(&nfc, uid, &uid_len, 500);
        double curr_time = get_time_sec();
        
        if (res == 0 && uid_len > 0) {
            // Kiểm tra trùng lặp thẻ (Debounce logic)
            bool is_same_card = (uid_len == last_uid_len) && (memcmp(uid, last_uid, uid_len) == 0);
            
            if (!is_same_card || (curr_time - last_scan_time > 2.0)) {
                printf("🎉 [C-CORE] ĐÃ PHÁT HIỆN THẺ! UID: [");
                for (int i = 0; i < uid_len; i++) {
                    printf("%02X%s", uid[i], (i < uid_len - 1) ? ":" : "");
                }
                printf("] (Độ dài: %d bytes)\n", uid_len);
                fflush(stdout);
                if (once) break;
                
                memcpy(last_uid, uid, uid_len);
                last_uid_len = uid_len;
                last_scan_time = curr_time;
            }
        } else {
            // Nếu đã nhấc thẻ ra khỏi vùng quét quá 2 giây, reset bộ nhớ đệm
            if (curr_time - last_scan_time > 2.0) {
                last_uid_len = 0;
            }
        }
        
        usleep(100000); // Ngủ 100ms giữa các chu kỳ quét
    }
    
    printf("\nĐang tắt kết nối PN532...\n");
    pn532_close(&nfc);
    printf("Hoàn tất dọn dẹp tài nguyên. Thoát chương trình C.\n");
    return 0;
}
