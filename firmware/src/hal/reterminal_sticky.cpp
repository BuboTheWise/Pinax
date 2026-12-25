// Sticky HAL scaffold. Hardware access is stubbed until board bring-up.
#include "reterminal_sticky.h"

namespace pinax::sticky {

hal::PanelController StickyDisplay::detect_controller() {
    // TODO(bring-up): reset panel, write PANEL_ID_CMD (0x70), read one byte over
    // 3-wire SPI. 0x07 -> SSD2677, other successful reads -> SSD1677.
    // A failed SPI transaction must fail init rather than guess a controller.
    controller_ = hal::PanelController::Unknown;
    return controller_;
}

bool StickyDisplay::init() {
    detect_controller();
    return true;
}

hal::DisplayInfo StickyDisplay::info() const {
    return {PANEL_WIDTH, PANEL_HEIGHT, true, controller_};
}

bool StickyDisplay::draw(const uint8_t*, size_t, hal::RefreshMode) {
    // TODO(bring-up): take the SPI2 bus lock, refresh, release.
    return true;
}

void StickyDisplay::sleep() {}

bool StickyInput::init() { return true; }

bool StickyInput::poll(hal::InputEvent*) { return false; }

bool StickyStorage::mount_flash() {
    // TODO: mount LittleFS partition "littlefs" at /littlefs.
    return true;
}

bool StickyStorage::mount_sd() {
    // TODO: power SD (PIN_SD_EN), mount FAT at /sdcard over SPI2 under the bus lock.
    sd_mounted_ = false;
    return sd_mounted_;
}

bool StickyStorage::sd_present() const { return sd_mounted_; }

const char* StickyStorage::books_dir(hal::StorageVolume volume) const {
    return volume == hal::StorageVolume::SdCard ? SD_BOOKS_DIR : FLASH_BOOKS_DIR;
}

bool StickyStorage::lock_spi_bus(uint32_t) {
    // TODO: take the shared SPI2 mutex (HARDWARE-STICKY.md §5).
    return true;
}

void StickyStorage::unlock_spi_bus() {}

bool StickyStorage::kv_get(const char*, const char*, void*, size_t*) { return false; }

bool StickyStorage::kv_set(const char*, const char*, const void*, size_t) { return true; }

bool StickyPower::init() {
    // TODO: drive PIN_POWER_HOLD and PIN_POWER_LOCK high early, or the board
    // powers off on battery.
#if PINAX_BUZZER_DEFAULT_MUTED
    set_buzzer_enabled(false);
#endif
    return true;
}

hal::PowerSource StickyPower::source() const { return hal::PowerSource::Usb; }

int StickyPower::battery_percent() const {
    // TODO: read BQ27220 state of charge.
    return -1;
}

void StickyPower::deep_sleep_until_button() {
    // TODO: wake on PIN_BTN_OK (and page buttons in Reader mode).
}

void StickyPower::set_buzzer_enabled(bool) {
    // TODO: LEDC on PIN_BUZZER only when enabled.
}

}  // namespace pinax::sticky
