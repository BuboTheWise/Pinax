// Offline Ebook Reader (docs/EBOOK-SPEC.md).
// Storage: microSD /sdcard/books/<slug>/ is primary; internal LittleFS
// /littlefs/books/<slug>/ is the fallback when no card is mounted.
// SD reads go through the shared SPI2 bus lock (HARDWARE-STICKY.md §5).
#pragma once

#include <cstddef>
#include <cstdint>

#include "pinax_hal.h"

namespace pinax::reader {

constexpr const char* SD_BOOKS_DIR = "/sdcard/books";
constexpr const char* FLASH_BOOKS_DIR = "/littlefs/books";
constexpr const char* PREPARED_FORMAT = "pinax-book-v1";
constexpr const char* CHAPTER_MARKER_PREFIX = "<<<CHAPTER ";

constexpr const char* NVS_NAMESPACE = "pinax_rd";
constexpr const char* NVS_KEY_MODE = "mode";
constexpr const char* NVS_KEY_LAST_BOOK = "last_book";
// Per-book bookmark keys are "bm_" + short hash of the slug (NVS key limit 15 chars).

struct Bookmark {
    char slug[48];
    uint16_t chapter;
    uint16_t page;
    uint32_t byte_offset;  // start of the page within the text file
};

struct Chapter {
    uint16_t index;
    char title[96];
    uint32_t offset;
    uint32_t length;
};

struct PageLayout {
    uint16_t chars_per_line;
    uint16_t lines_per_page;
};

class EbookReader {
public:
    explicit EbookReader(hal::Storage& storage) : storage_(storage) {}

    // Picks the primary volume when the SD card is mounted, else flash.
    hal::StorageVolume library_volume();
    const char* library_dir();

    bool open_book(const char* slug);
    void close_book();

    bool next_page();
    bool prev_page();
    bool goto_chapter(uint16_t chapter);

    const Bookmark& position() const { return bookmark_; }
    bool save_bookmark();
    bool restore_bookmark(const char* slug);

    // Reader mode keeps the Wi-Fi radio off (EBOOK-SPEC.md §8).
    static constexpr bool kWifiOffInReaderMode = true;

private:
    hal::Storage& storage_;
    Bookmark bookmark_{};
    Chapter chapters_[256]{};
    uint16_t chapter_count_ = 0;
};

// Page-break helper that never splits a UTF-8 sequence. Returns the byte length
// of the next page starting at text[0..len).
size_t next_page_bytes(const char* text, size_t len, const PageLayout& layout);

}  // namespace pinax::reader
