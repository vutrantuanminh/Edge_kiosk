/**
 * @file pn532_i2c.h
 * @brief PN532 RFID/NFC Driver over Linux I2C bus (/dev/i2c-*)
 * @author DATN Kiosk Project
 */

#ifndef PN532_I2C_H
#define PN532_I2C_H

#include <stdint.h>
#include <stdbool.h>

#define PN532_I2C_DEFAULT_ADDR    0x24
#define PN532_I2C_DEFAULT_DEVICE  "/dev/i2c-1"

#define PN532_PREAMBLE            0x00
#define PN532_STARTCODE1          0x00
#define PN532_STARTCODE2          0xFF
#define PN532_POSTAMBLE           0x00

#define PN532_HOSTTOPN532         0xD4
#define PN532_PN532TOHOST         0xD5

// Lệnh PN532 chuẩn
#define PN532_CMD_GETFIRMWAREVERSION 0x02
#define PN532_CMD_SAMCONFIGURATION   0x14
#define PN532_CMD_INLISTPASSIVETARGET 0x4A

typedef struct {
    int i2c_fd;
    uint8_t i2c_addr;
} pn532_t;

/**
 * @brief Khởi tạo kết nối I2C tới PN532
 * @param dev Cấu trúc pn532_t
 * @param i2c_device Đường dẫn file thiết bị (vd: "/dev/i2c-1")
 * @param i2c_addr Địa chỉ I2C 7-bit (mặc định 0x24)
 * @return 0 nếu thành công, số âm nếu thất bại
 */
int pn532_init(pn532_t *dev, const char *i2c_device, uint8_t i2c_addr);

/**
 * @brief Đóng kết nối I2C
 */
void pn532_close(pn532_t *dev);

/**
 * @brief Đọc thông tin Firmware Version để xác thực chip
 * @param dev Con trỏ pn532_t
 * @param ic Mã IC (vd: 0x32 = PN532)
 * @param ver Phiên bản chính (vd: 1)
 * @param rev Phiên bản sửa đổi (vd: 6)
 * @param support Cờ hỗ trợ
 * @return 0 nếu thành công
 */
int pn532_get_firmware_version(pn532_t *dev, uint8_t *ic, uint8_t *ver, uint8_t *rev, uint8_t *support);

/**
 * @brief Cấu hình SAM (Security Access Module) sang Normal Mode
 * @return 0 nếu thành công
 */
int pn532_sam_config(pn532_t *dev);

/**
 * @brief Quét tìm thẻ thụ động ISO14443A (Mifare)
 * @param dev Con trỏ pn532_t
 * @param uid Bộ đệm lưu mã UID đọc được
 * @param uid_len Trả về độ dài UID (4 hoặc 7 byte)
 * @param timeout_ms Thời gian chờ quét (mili-giây)
 * @return 0 nếu phát hiện thẻ, số âm nếu không có thẻ hoặc lỗi
 */
int pn532_read_passive_target(pn532_t *dev, uint8_t *uid, uint8_t *uid_len, int timeout_ms);

#endif // PN532_I2C_H
