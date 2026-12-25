// Reference Target #1: Seeed Studio reTerminal Sticky (ESP32-S3R8).
// Pin map: docs/HARDWARE-STICKY.md §3 (verify on hardware).
#pragma once

#include "pinax_hal.h"

namespace pinax::sticky {

// Power
constexpr int PIN_POWER_HOLD = 45;
constexpr int PIN_POWER_LOCK = 46;
constexpr int PIN_EXTERNAL_POWER = 9;
constexpr int PIN_BAT_CHG_EN = 39;
// Buttons (active low)
constexpr int PIN_BTN_OK = 4;  // AI / OK / power, deep-sleep wake pin
constexpr int PIN_BTN_UP = 5;
constexpr int PIN_BTN_DOWN = 6;
// Passive buzzer (muted by default)
constexpr int PIN_BUZZER = 48;
// PDM microphone
constexpr int PIN_MIC_CLK = 19;
constexpr int PIN_MIC_DATA = 20;
constexpr int PIN_MIC_EN = 38;
// Sensor I2C
constexpr int PIN_SENSOR_SCL = 0;
constexpr int PIN_SENSOR_SDA = 1;
constexpr uint8_t BQ27220_ADDR = 0x55;
// Touch
constexpr int PIN_TOUCH_SCL = 2;
constexpr int PIN_TOUCH_SDA = 3;
// ePaper on SPI2
constexpr int PIN_EPD_CLK = 13;
constexpr int PIN_EPD_MOSI = 14;
constexpr int PIN_EPD_CS = 15;
constexpr int PIN_EPD_DC = 16;
constexpr int PIN_EPD_RST = 17;
constexpr int PIN_EPD_BUSY = 18;
constexpr int PIN_EPD_EN = 47;
// microSD shares SPI2 with the panel
constexpr int PIN_SD_CS = 8;
constexpr int PIN_SD_EN = 10;
constexpr int PIN_SD_DETECT = 11;
constexpr int PIN_SD_MISO = 12;

constexpr uint16_t PANEL_WIDTH = 800;
constexpr uint16_t PANEL_HEIGHT = 480;
// Controller probe: command 0x70, ID 0x07 means SSD2677 (HARDWARE-STICKY.md §4).
constexpr uint8_t PANEL_ID_CMD = 0x70;
constexpr uint8_t SSD2677_CHIP_ID = 0x07;

constexpr const char* SD_BOOKS_DIR = "/sdcard/books";
constexpr const char* FLASH_BOOKS_DIR = "/littlefs/books";

class StickyDisplay : public hal::Display {
public:
    bool init() override;
    hal::DisplayInfo info() const override;
    bool draw(const uint8_t* framebuffer, size_t len, hal::RefreshMode mode) override;
    void sleep() override;
    hal::PanelController detect_controller();
private:
    hal::PanelController controller_ = hal::PanelController::Unknown;
};

class StickyInput : public hal::Input {
public:
    bool init() override;
    bool poll(hal::InputEvent* out) override;
};

class StickyStorage : public hal::Storage {
public:
    bool mount_flash() override;
    bool mount_sd() override;
    bool sd_present() const override;
    const char* books_dir(hal::StorageVolume volume) const override;
    bool lock_spi_bus(uint32_t timeout_ms) override;
    void unlock_spi_bus() override;
    bool kv_get(const char* ns, const char* key, void* out, size_t* len) override;
    bool kv_set(const char* ns, const char* key, const void* data, size_t len) override;
private:
    bool sd_mounted_ = false;
};

class StickyPower : public hal::Power {
public:
    bool init() override;
    hal::PowerSource source() const override;
    int battery_percent() const override;
    void deep_sleep_until_button() override;
    void set_buzzer_enabled(bool enabled) override;
};

}  // namespace pinax::sticky
