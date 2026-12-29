# Pinax Offline Ebook Reader Specification

Status: draft specification. **Not in Phase 1 (MVP).** Scaffold present under
`firmware/src/reader/` and `tools/pinax-provision.py`; reader behavior is not implemented
yet. Implement this spec in a later phase (SPEC.md §8).
Parent specification: [SPEC.md](SPEC.md). Hardware: [HARDWARE-STICKY.md](HARDWARE-STICKY.md).

## 1. Purpose

Pinax doubles as a pocket e-reader. **Reader mode** shows books stored on the device,
works with no network at all, and keeps the reading position across deep sleep and power
loss. It is meant for an offline library shelf such as the public-domain lore EPUBs and
plain-text extracts of reference manuals served by a local library node.

## 2. Supported book formats

| Format | Device handling |
|---|---|
| Plain text (`.txt`) and Markdown (`.md`) | Read directly. Markdown is rendered minimally: headings as bold lines, list markers kept, emphasis markers removed. |
| Prepared book (`.txt` + `.json` sidecar) | Produced on the host by `tools/pinax-provision.py prepare-epub`. Preferred format: chapter index in the sidecar, UTF-8 text, no markup. |
| EPUB 3 (`.epub`) | Either prepared on the host (preferred) or unzipped on the device into the prepared format on first open. On-device preparation is optional and must not block reading of prepared books. |

### 2.1 Prepared book format (`pinax-book-v1`)

For a book slug `<slug>`:

- `<slug>.txt`: UTF-8 text. Chapters appear in spine order. Each chapter starts with a
  line `<<<CHAPTER n>>>` (n starting at 0), followed by the chapter title line, a blank
  line, and paragraphs separated by blank lines. Footnote reference markers are removed.
- `<slug>.json`: metadata sidecar:

```json
{
  "format": "pinax-book-v1",
  "slug": "homeric-hymns",
  "title": "The Homeric Hymns",
  "creator": "Anonymous (Homeric Hymns)",
  "language": "en",
  "text_file": "homeric-hymns.txt",
  "chapters": [
    {"index": 0, "title": "I. To Dionysus", "offset": 0, "length": 1234}
  ]
}
```

`offset` and `length` are **byte** offsets into the UTF-8 text file and cover the chapter
from its `<<<CHAPTER n>>>` marker up to (not including) the next marker.

## 3. Storage: microSD primary, internal flash fallback

- **Primary:** the Sticky microSD slot (4–256 GB), directory `/sdcard/books/<slug>/`.
  One directory per book holds the prepared `.txt` and `.json` (or a plain `.txt`/`.md`).
- **Fallback:** when no microSD card is inserted or the card cannot be mounted, the
  internal LittleFS partition, directory `/littlefs/books/<slug>/`.
- At library scan the reader lists `/sdcard/books/` if the card is mounted, otherwise
  `/littlefs/books/`. If both contain books, the SD list is shown first and flash-only
  books are appended.
- The microSD card shares SPI2 with the e-paper panel. Every SD transaction takes the
  shared SPI2 bus mutex, never runs while a panel refresh is reading from the panel, and
  stays short so page turns are not delayed (HARDWARE-STICKY.md §5). The reader reads one
  page-sized window (a few KB) at a time rather than loading a whole book.
- Bookmarks live in NVS, not on the book storage, so they survive card removal.
- The card is reserved for reader content: books now, and cached articles later.
  Kanban is live-only and stores no board data or pending changes on the card
  (KANBAN-SPEC.md §6).

## 4. Getting books onto the device

1. **USB-C:** `tools/pinax-provision.py push-book <book>` copies a prepared book (or a
   plain `.txt`/`.md`) to the device. Default destination is `/sdcard/books/<slug>/`;
   `--storage flash` selects `/littlefs/books/<slug>/`. `--dest <dir>` stages the same
   directory layout on the host (for copying onto a card with a card reader).
2. **Card reader:** copy prepared book directories to `books/` on a FAT32 microSD card.
3. **Local LAN:** optional pull from a local library node over plain HTTP on the LAN
   (`GET <library-url>/books/` listing, then each file). No internet and no account.
   The exact listing format of a library node is **TBD**; until defined, USB-C and card
   reader transfer are the supported paths.

## 5. Reader layout (minimalist, stock-inspired)

800×480, portrait or landscape per the display rotation setting.

```text
+--------------------------------------------------------------+
| The Homeric Hymns                          Ch 2/36           |  <- thin header
|--------------------------------------------------------------|
|                                                              |
|   body text, ragged right or justified, generous margins     |
|   ...                                                        |
|                                                              |
|--------------------------------------------------------------|
| < book            page 4/11 in chapter            37%        |  <- footer
+--------------------------------------------------------------+
```

- Header: book title (truncated) and chapter position.
- Body: one page of text. Page breaks never split a UTF-8 character.
- Footer: current page within the chapter, chapter page count, and whole-book progress
  percentage.
- Library screen: list of books with title and progress; Up/Down selects, OK opens.
- Partial refresh for page turns; full refresh after the configured number of partial
  refreshes (SPEC.md §3.2) to clear ghosting.

## 6. Controls

| Input | Library screen | Reading screen |
|---|---|---|
| Down (short) | next book | next page |
| Up (short) | previous book | previous page |
| OK (short) | open selected book | show/hide footer details |
| OK (long, ≥ 1.5 s) | switch to Kanban / Hermes mode | switch to Kanban / Hermes mode |
| Up + Down together (long) | open chapter list | open chapter list |

In Kanban / Hermes mode, the same OK long-press switches back to Reader mode. The last
active mode is stored in NVS and restored at boot. Touch swipes left/right may mirror
Down/Up page turns.

## 7. Bookmarks (NVS)

- Namespace `pinax_rd`.
- `mode`: last active mode (`reader` or `hermes`).
- `last_book`: slug of the last opened book.
- Per book key `bm_<hash>` (hash of the slug, so keys stay within the 15-character NVS
  key limit): slug, chapter index, page index within the chapter, and byte offset of the
  page start.
- Saved on every page turn (debounced to at most one NVS write per 5 s, and always before
  deep sleep). Restored on wake and after power loss. If the stored book is missing, the
  library screen is shown.

## 8. Power and offline behavior

- Reader mode never needs Wi-Fi. Entering Reader mode turns the Wi-Fi radio **off**
  unless a LAN library sync was explicitly requested.
- After the idle timeout the panel sleeps (image retained) and the device enters deep
  sleep; any page button wakes it and restores the bookmark.
- Target: multi-week battery life when used only as a reader, because the radio stays off
  and e-paper draws power only while refreshing. Measure during bring-up.
- Buzzer stays muted (quiet-home default).

## 9. Requirements

| ID | Requirement |
|---|---|
| E1 | Read `.txt`, `.md`, and `pinax-book-v1` prepared books |
| E2 | Accept EPUB 3 prepared on the host; optional on-device preparation |
| E3 | microSD `/sdcard/books/` primary, LittleFS `/littlefs/books/` fallback |
| E4 | SD access serialized with the panel through the SPI2 mutex |
| E5 | Prev/Next page with Up/Down; OK long-press toggles Reader and Kanban / Hermes mode |
| E6 | NVS bookmark per book (chapter, page, byte offset) survives deep sleep |
| E7 | Wi-Fi off in Reader mode unless a LAN sync is requested |
| E8 | USB-C `push-book` transfer with SD default and flash option |
