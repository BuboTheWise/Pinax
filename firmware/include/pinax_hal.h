// Pinax Core hardware-abstraction interfaces.
// Core code depends only on these interfaces. Targets implement them and own
// pin numbers, panel controllers, and vendor SDK types.
#pragma once

#include <cstddef>
#include <cstdint>

#ifndef PINAX_BUZZER_DEFAULT_MUTED
#define PINAX_BUZZER_DEFAULT_MUTED 1
#endif

namespace pinax::hal {

enum class RefreshMode : uint8_t { Full, Partial, Gray4 };
enum class PanelController : uint8_t { Unknown, SSD1677, SSD2677 };

struct DisplayInfo {
    uint16_t width;
    uint16_t height;
    bool supports_gray4;
    PanelController controller;
};

class Display {
public:
    virtual ~Display() = default;
    virtual bool init() = 0;
    virtual DisplayInfo info() const = 0;
    // 1-bit framebuffer, row-major, MSB first.
    virtual bool draw(const uint8_t* framebuffer, size_t len, RefreshMode mode) = 0;
    virtual void sleep() = 0;
};

enum class Button : uint8_t { Ok, Up, Down };
enum class ButtonEvent : uint8_t { Press, Release, LongPress, Repeat };

struct InputEvent {
    Button button;
    ButtonEvent event;
    uint32_t held_ms;
};

class Input {
public:
    virtual ~Input() = default;
    virtual bool init() = 0;
    // Returns false when no event is pending.
    virtual bool poll(InputEvent* out) = 0;
};

class AudioIn {
public:
    virtual ~AudioIn() = default;
    virtual bool init() = 0;
    // 16 kHz, 16-bit mono PCM. Microphone power is on only while capturing.
    virtual bool start() = 0;
    virtual size_t read(int16_t* samples, size_t count) = 0;
    virtual void stop() = 0;
};

enum class StorageVolume : uint8_t { SdCard, InternalFlash };

class Storage {
public:
    virtual ~Storage() = default;
    virtual bool mount_flash() = 0;      // LittleFS fallback volume
    virtual bool mount_sd() = 0;         // primary volume; false when no card
    virtual bool sd_present() const = 0;
    virtual const char* books_dir(StorageVolume volume) const = 0;
    // Shared SPI2 bus arbitration between the panel and the microSD card.
    virtual bool lock_spi_bus(uint32_t timeout_ms) = 0;
    virtual void unlock_spi_bus() = 0;
    // Key-value store (NVS) for config and reader bookmarks.
    virtual bool kv_get(const char* ns, const char* key, void* out, size_t* len) = 0;
    virtual bool kv_set(const char* ns, const char* key, const void* data, size_t len) = 0;
};

struct HttpResponse {
    int status;
    const char* body;
    size_t body_len;
};

class Transport {
public:
    virtual ~Transport() = default;
    virtual bool wifi_connect(const char* ssid, const char* password) = 0;
    virtual void wifi_off() = 0;
    virtual bool request(const char* method, const char* url, const char* bearer,
                         const char* body, size_t body_len, HttpResponse* out) = 0;
};

enum class PowerSource : uint8_t { Usb, Battery };

class Power {
public:
    virtual ~Power() = default;
    virtual bool init() = 0;  // includes the power latch
    virtual PowerSource source() const = 0;
    virtual int battery_percent() const = 0;
    virtual void deep_sleep_until_button() = 0;
    // Quiet-home default: muted unless the user opts in.
    virtual void set_buzzer_enabled(bool enabled) = 0;
};

}  // namespace pinax::hal
