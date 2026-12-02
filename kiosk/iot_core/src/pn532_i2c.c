/**
 * @file pn532_i2c.c
 * @brief PN532 RFID/NFC Driver Implementation in Pure C (Linux I2C)
 *
 * Jetson Nano I2C mapping (confirmed via adafruit-blinka):
 *   board.SCL = GEN1_I2C_SCL -> portId=0 -> /dev/i2c-0
 *   board.SDA = GEN1_I2C_SDA -> portId=0 -> /dev/i2c-0
 * => PN532 is at /dev/i2c-0, address 0x24
 */

#include "pn532_i2c.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <linux/i2c-dev.h>
#include <time.h>
#include <errno.h>

#define ACK_TIMEOUT_MS   300
#define RESP_TIMEOUT_MS  800

static const uint8_t pn532_ack[] = {0x00, 0x00, 0xFF, 0x00, 0xFF, 0x00};

/* ── Helpers ─────────────────────────────────────────────────────────── */

static void delay_ms(int ms) {
    usleep(ms * 1000);
}

static uint64_t get_time_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000 + (ts.tv_nsec / 1000000);
}

/* ── Public API ─────────────────────────────────────────────────────── */

int pn532_init(pn532_t *dev, const char *i2c_device, uint8_t i2c_addr) {
    if (!dev) return -1;

    const char *dev_path = (i2c_device && i2c_device[0]) ? i2c_device : PN532_I2C_DEFAULT_DEVICE;
    dev->i2c_addr = i2c_addr ? i2c_addr : PN532_I2C_DEFAULT_ADDR;


    dev->i2c_fd = open(dev_path, O_RDWR);
    if (dev->i2c_fd < 0) {
        perror("pn532_init: Cannot open I2C device");
        return -1;
    }

    if (ioctl(dev->i2c_fd, I2C_SLAVE, dev->i2c_addr) < 0) {
        perror("pn532_init: ioctl I2C_SLAVE failed");
        close(dev->i2c_fd);
        dev->i2c_fd = -1;
        return -1;
    }

    delay_ms(10);
    return 0;
}

void pn532_close(pn532_t *dev) {
    if (dev && dev->i2c_fd >= 0) {
        close(dev->i2c_fd);
        dev->i2c_fd = -1;
    }
}

/* ── Private helpers ─────────────────────────────────────────────────── */

static int pn532_write_command(pn532_t *dev, const uint8_t *cmd, uint8_t cmd_len) {
    if (!dev || dev->i2c_fd < 0 || !cmd || cmd_len == 0) return -1;

    uint8_t frame[256];
    uint8_t frame_len = 0;

    uint8_t len = cmd_len + 1;           /* payload = TFI + cmd bytes */
    uint8_t lcs = (~len + 1) & 0xFF;    /* length checksum */

    frame[frame_len++] = PN532_PREAMBLE;
    frame[frame_len++] = PN532_STARTCODE1;
    frame[frame_len++] = PN532_STARTCODE2;
    frame[frame_len++] = len;
    frame[frame_len++] = lcs;
    frame[frame_len++] = PN532_HOSTTOPN532;

    uint8_t dcs = PN532_HOSTTOPN532;
    for (uint8_t i = 0; i < cmd_len; i++) {
        frame[frame_len++] = cmd[i];
        dcs += cmd[i];
    }
    frame[frame_len++] = (~dcs + 1) & 0xFF;
    frame[frame_len++] = PN532_POSTAMBLE;


    if (write(dev->i2c_fd, frame, frame_len) != (ssize_t)frame_len) {
        return -1;
    }
    delay_ms(5);
    return 0;
}

static int pn532_wait_ready(pn532_t *dev, int timeout_ms) {
    uint64_t start = get_time_ms();
    uint8_t status = 0;

    while ((get_time_ms() - start) < (uint64_t)timeout_ms) {
        if (read(dev->i2c_fd, &status, 1) == 1) {
            if (status & 0x01) return 0;  /* bit0=1 -> ready */
        }
        delay_ms(10);
    }
    return -1;  /* timeout - caller decides whether to fail or retry */
}

static int pn532_read_ack(pn532_t *dev) {
    if (pn532_wait_ready(dev, ACK_TIMEOUT_MS) < 0) return -1;

    uint8_t buf[7];
    int n = read(dev->i2c_fd, buf, 7);


    if (n != 7) return -1;
    if (memcmp(&buf[1], pn532_ack, 6) == 0) return 0;
    return -1;
}

static int pn532_read_response(pn532_t *dev, uint8_t expected_cmd,
                               uint8_t *resp, uint8_t *resp_len, int timeout_ms) {
    /* Poll ready-bit. PN532 keeps it 0 until it has data (e.g. card found).
     * When no card is present this returns -1 and the caller retries. */
    if (pn532_wait_ready(dev, timeout_ms) < 0) return -1;

    uint8_t buf[64];
    int n = read(dev->i2c_fd, buf, sizeof(buf));


    if (n < 7) return -1;

    /* Skip status byte [0], find preamble 0x00 0x00 0xFF */
    int idx = 1;
    while (idx < n - 3) {
        if (buf[idx] == 0x00 && buf[idx+1] == 0x00 && buf[idx+2] == 0xFF) {
            idx += 3;
            break;
        }
        idx++;
    }
    if (idx >= n - 3) return -1;

    uint8_t len  = buf[idx++];
    uint8_t lcs  = buf[idx++];
    if (((len + lcs) & 0xFF) != 0x00) return -1;

    uint8_t tfi  = buf[idx++];
    if (tfi != PN532_PN532TOHOST) return -1;

    uint8_t cmd_resp = buf[idx++];
    if (cmd_resp != (expected_cmd + 1)) return -1;

    uint8_t data_len = len - 2;
    if (resp && resp_len) {
        *resp_len = data_len;
        memcpy(resp, &buf[idx], data_len);
    }
    return 0;
}

/* ── Public commands ─────────────────────────────────────────────────── */

int pn532_get_firmware_version(pn532_t *dev, uint8_t *ic, uint8_t *ver,
                               uint8_t *rev, uint8_t *support) {
    uint8_t cmd[] = {PN532_CMD_GETFIRMWAREVERSION};
    if (pn532_write_command(dev, cmd, sizeof(cmd)) < 0) return -1;
    if (pn532_read_ack(dev) < 0) return -1;

    uint8_t resp[16];
    uint8_t resp_len = 0;
    if (pn532_read_response(dev, PN532_CMD_GETFIRMWAREVERSION,
                            resp, &resp_len, RESP_TIMEOUT_MS) < 0) return -1;

    if (resp_len >= 4) {
        if (ic)      *ic      = resp[0];
        if (ver)     *ver     = resp[1];
        if (rev)     *rev     = resp[2];
        if (support) *support = resp[3];
        return 0;
    }
    return -1;
}

int pn532_sam_config(pn532_t *dev) {
    uint8_t cmd[] = {PN532_CMD_SAMCONFIGURATION, 0x01, 0x14, 0x01};
    if (pn532_write_command(dev, cmd, sizeof(cmd)) < 0) return -1;
    if (pn532_read_ack(dev) < 0) return -1;

    uint8_t resp[8];
    uint8_t resp_len = 0;
    return pn532_read_response(dev, PN532_CMD_SAMCONFIGURATION,
                               resp, &resp_len, RESP_TIMEOUT_MS);
}

int pn532_read_passive_target(pn532_t *dev, uint8_t *uid,
                              uint8_t *uid_len, int timeout_ms) {
    uint8_t cmd[] = {PN532_CMD_INLISTPASSIVETARGET, 0x01, 0x00};
    if (pn532_write_command(dev, cmd, sizeof(cmd)) < 0) return -1;
    if (pn532_read_ack(dev) < 0) return -1;

    uint8_t resp[32];
    uint8_t resp_len = 0;
    if (pn532_read_response(dev, PN532_CMD_INLISTPASSIVETARGET,
                            resp, &resp_len, timeout_ms) < 0) return -1;

    if (resp_len < 6 || resp[0] < 1) return -1;

    uint8_t id_len = resp[5];
    if (id_len > 10 || resp_len < (uint8_t)(6 + id_len)) return -1;

    if (uid && uid_len) {
        *uid_len = id_len;
        memcpy(uid, &resp[6], id_len);
    }
    return 0;
}
