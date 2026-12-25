#include "ebook_reader.h"

#include <cstring>

namespace pinax::reader {

hal::StorageVolume EbookReader::library_volume() {
    return storage_.sd_present() ? hal::StorageVolume::SdCard : hal::StorageVolume::InternalFlash;
}

const char* EbookReader::library_dir() {
    return library_volume() == hal::StorageVolume::SdCard ? SD_BOOKS_DIR : FLASH_BOOKS_DIR;
}

bool EbookReader::open_book(const char* slug) {
    // TODO: look in /sdcard/books/<slug>/ first, then /littlefs/books/<slug>/;
    // load <slug>.json chapter index; restore bookmark.
    if (slug == nullptr) return false;
    std::strncpy(bookmark_.slug, slug, sizeof(bookmark_.slug) - 1);
    return restore_bookmark(slug);
}

void EbookReader::close_book() { save_bookmark(); }

bool EbookReader::next_page() {
    // TODO: advance by next_page_bytes(); cross into the next chapter at its end.
    bookmark_.page++;
    return save_bookmark();
}

bool EbookReader::prev_page() {
    if (bookmark_.page > 0) bookmark_.page--;
    return save_bookmark();
}

bool EbookReader::goto_chapter(uint16_t chapter) {
    if (chapter >= chapter_count_ && chapter_count_ != 0) return false;
    bookmark_.chapter = chapter;
    bookmark_.page = 0;
    bookmark_.byte_offset = chapters_[chapter].offset;
    return save_bookmark();
}

bool EbookReader::save_bookmark() {
    // TODO: debounce NVS writes (at most one per 5 s), always flush before deep sleep.
    return storage_.kv_set(NVS_NAMESPACE, NVS_KEY_LAST_BOOK, &bookmark_, sizeof(bookmark_));
}

bool EbookReader::restore_bookmark(const char* slug) {
    // TODO: read the per-book key "bm_<hash>" holding chapter, page, byte offset.
    Bookmark stored{};
    size_t len = sizeof(stored);
    if (storage_.kv_get(NVS_NAMESPACE, NVS_KEY_LAST_BOOK, &stored, &len) &&
        len == sizeof(stored) &&
        std::strncmp(stored.slug, slug, sizeof(stored.slug)) == 0) {
        bookmark_ = stored;
        return true;
    }
    bookmark_.chapter = 0;
    bookmark_.page = 0;
    bookmark_.byte_offset = 0;
    return true;
}

size_t next_page_bytes(const char* text, size_t len, const PageLayout& layout) {
    size_t lines = 0;
    size_t col = 0;
    size_t i = 0;
    while (i < len && lines < layout.lines_per_page) {
        unsigned char c = static_cast<unsigned char>(text[i]);
        size_t clen = c < 0x80 ? 1 : (c >> 5) == 0x6 ? 2 : (c >> 4) == 0xE ? 3 : (c >> 3) == 0x1E ? 4 : 1;
        if (i + clen > len) break;
        if (c == '\n') {
            lines++;
            col = 0;
        } else if (++col >= layout.chars_per_line) {
            lines++;
            col = 0;
        }
        i += clen;
    }
    return i;
}

}  // namespace pinax::reader
