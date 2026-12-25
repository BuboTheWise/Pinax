// Pinax firmware entry point (scaffold).
#include "pinax_hal.h"
#include "hal/reterminal_sticky.h"
#include "reader/ebook_reader.h"
#include "ui/screens.h"

#if defined(ESP_PLATFORM)
#include "esp_log.h"
#endif

extern "C" void app_main(void) {
    static pinax::sticky::StickyPower power;
    static pinax::sticky::StickyDisplay display;
    static pinax::sticky::StickyInput input;
    static pinax::sticky::StickyStorage storage;

    power.init();  // power latch + buzzer muted by default
    display.init();
    input.init();
    storage.mount_flash();
    storage.mount_sd();  // primary book storage when a card is present

    pinax::reader::EbookReader reader(storage);
#if defined(ESP_PLATFORM)
    ESP_LOGI("pinax", "Pinax scaffold booted; panel=%d; books=%s; start=%s",
             static_cast<int>(display.info().controller), reader.library_dir(),
             pinax::ui::screen_name(pinax::ui::Screen::SetupAp));
#endif
    (void)reader;
    // TODO: if no stored config, show Setup AP screen and accept USB-C serial config.
    // TODO: main loop: input events, OK long-press mode switch, screen rendering,
    // Kanban polling in Kanban / Hermes mode, deep sleep when idle.
}
