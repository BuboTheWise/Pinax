# Reference Target #1 — Seeed Studio reTerminal Sticky

Status: hardware reference for Pinax. Sources: Seeed Studio product page (SKU
`100056818`), the display controller change notice dated 2026-11-11 (as reported by
resellers), and pin maps published in open-source community firmware for the board.
Values marked **verify on hardware** should be confirmed on the physical unit during
bring-up.

## 1. Overview

The reTerminal Sticky is a 3.97" magnetic ePaper note display. It suits Pinax because it is
small, wall- or fridge-mountable, readable without power, touch- and button-operated, has a
microphone for push-to-talk, and runs an ESP32-S3 with Wi-Fi and BLE.

## 2. Specifications

| Item | Value |
|---|---|
| SKU | `100056818` |
| MCU | ESP32-S3R8, dual-core Xtensa LX7 |
| PSRAM | 8 MB (octal) |
| Flash | 32 MB |
| Display | 3.97" monochrome ePaper, 800×480, 4-level grayscale |
| Display controller | **SSD1677** (earlier units) or **SSD2677** (units after the 2026-11-11 change notice); both ship under the same SKU |
| Touch | Capacitive, GT911 controller |
| Buttons | AI (OK, top), Up, Down, plus Reset |
| Microphone | Single PDM microphone (behind a load switch) |
| Sound output | Passive buzzer only — **no speaker** |
| Sensors | SHT40 temperature/humidity; LSM6DS3TR-C 6-axis IMU; PCF8563 RTC; BQ27220 battery fuel gauge |
| Storage | microSD slot (Seeed lists 4–256 GB support); shares the SPI bus with the display |
| Wireless | 2.4 GHz Wi-Fi and **BLE 5.0** |
| Bluetooth audio | **Not supported**: ESP32-S3 has no Classic Bluetooth (BR/EDR) and no LE Audio, so no A2DP/HFP audio devices |
| Battery | 750 mAh LiPo, USB-C charging (BQ25616 charger) |
| USB | USB-C through a CH343 USB-serial bridge (opening the port resets the board) |
| Mounting | Built-in magnet |
| Size / weight | 106 × 65.5 × 7.3 mm, 70 g |
| Operating temperature | 0 °C to 45 °C |
| Screen finish | Matte screen on units from late October 2026 (a glossy look means the protective film is still on) |

## 3. Pin map

From community firmware pin maps derived from Seeed's open-source examples (**verify on
hardware**).

| Function | GPIO / bus |
|---|---|
| Power latch (both must go high at boot or the board powers off on battery) | GPIO45, GPIO46 |
| Button AI/OK (deep-sleep wake pin), active low | GPIO4 |
| Button Up, active low | GPIO5 |
| Button Down, active low | GPIO6 |
| Charger enable (BQ25616, active low) | GPIO39 |
| External (USB) power detect | GPIO9 |
| Sensor I2C (SCL / SDA): SHT40 `0x44`, BQ27220 `0x55`, PCF8563 `0x51`, LSM6DS3 `0x6A` | GPIO0 / GPIO1 (GPIO0 is a strapping pin) |
| ePaper SPI2: CLK, MOSI (3-wire data), CS, DC, RST, BUSY, panel power | GPIO13, GPIO14, GPIO15, GPIO16, GPIO17, GPIO18, GPIO47 |
| microSD: CS, power enable, card detect, MISO (shared SPI2) | GPIO8, GPIO10, GPIO11, GPIO12 |
| Touch GT911 I2C (SCL / SDA), INT, RST, power | GPIO2 / GPIO3, GPIO21, GPIO41, GPIO42 |
| Passive buzzer (PWM) | **GPIO48** |
| PDM microphone: CLK, DATA, power enable | GPIO19, GPIO20, GPIO38 (GPIO19/20 are the chip's native USB pins, reused because USB goes through the CH343) |

## 4. Display controller revisions (SSD1677 / SSD2677)

- Firmware must support **both** controllers. Flashing firmware built for only one
  controller can leave the screen unusable.
- Detection used by community firmware: at boot, reset the panel, send command `0x70`, and
  read the ID; ID `0x07` selects the SSD2677 path, any other successful read selects the
  legacy SSD1677 path. A failed SPI transaction should stop initialization rather than pick
  a controller silently. Log the detected controller; show it in Settings (SPEC.md §6.5).
- The panel uses 3-wire half-duplex SPI: reads and writes share MOSI (GPIO14); GPIO12 stays
  available as SD MISO. Community code clocks SPI at about 2 MHz (SSD2677 read limit
  2.5 MHz).
- SSD2677 differences reported by community drivers: low-active BUSY, longer timeout
  (about 30 s), temperature-selected waveforms (can use the board's SHT40 reading), and
  full-frame two-bit transfers for monochrome, partial and four-gray refreshes.
- Pinax approach: runtime detection by default; optional build-time override
  (`PINAX_STICKY_PANEL=ssd1677|ssd2677|auto`) for debugging. Both paths implement the same
  Display HAL: full refresh, partial refresh, 4-gray, rotation, sleep.
- Validate on each revision: all four gray levels, partial refresh ghosting, rotation,
  sleep/wake. Support for an SSD2677 unit is **verify on hardware** until tested.

## 5. Shared SPI bus (display + microSD)

The microSD card and the ePaper panel share SPI2. The target driver must serialize access
with a mutex, never access the SD card during a panel refresh that reads from the panel,
and keep SD transactions short so UI refreshes are not delayed. The microSD card is the
primary storage for offline Ebook Reader books (`/sdcard/books/`, and later cached
articles), with internal LittleFS flash as the fallback when no card is inserted
(EBOOK-SPEC.md §3). Kanban is live-only and stores nothing on the card.

## 6. Audio

- **Input:** one PDM microphone. Capture 16 kHz, 16-bit mono PCM for speech-to-text on the
  Hermes host. Power the mic only while recording (GPIO38 load switch).
- **Output:** passive buzzer on GPIO48. **Muted by default** (quiet-home default). Optional
  opt-in tones in Settings. There is no speaker, so spoken replies are not played.
- Push-to-talk: hold the AI button (GPIO4) to record; release to send.

## 7. Power modes

| Mode | Behavior |
|---|---|
| **Docked (USB-C)** | Always-on UI; Wi-Fi stays connected; periodic Kanban polling or event stream; screen refresh on change; charging |
| **Battery, active** | Wi-Fi connected while interacting; light sleep between inputs |
| **Battery, idle** | After idle timeout: panel sleeps (image retained), Wi-Fi off, deep sleep; wake on AI button (and touch if configured, **verify on hardware**) |

Boot requirement: drive the power latch pins (GPIO45/46) high early, otherwise the board
switches off on battery. Battery level and charging state come from the BQ27220 gauge and
USB power detect (GPIO9).

Rough battery expectation: e-ink draws power only while refreshing, so lifetime depends
mostly on Wi-Fi activity and refresh frequency; measure during bring-up.

## 8. Firmware stack recommendation

| Option | Pros | Cons |
|---|---|---|
| **ESP-IDF (C/C++)**, optionally via PlatformIO | Full control of PSRAM, tasks, deep sleep, BLE GATT, PDM; access to community ESP-IDF Sticky drivers (panel component supporting SSD1677/SSD2677); best fit for a clean standalone firmware with a hardware-abstraction layer | More setup and boilerplate |
| Arduino core (C++) via PlatformIO / arduino-cli | Simpler start; community Sticky firmware exists on it | Less control over memory and BLE details; HAL boundaries harder to keep clean |
| ESPHome | Fast YAML dashboards, Home Assistant integration | Configuration framework rather than an application firmware; custom interactive UX (Kanban navigation, offline queue, BLE bridge protocol) is awkward; couples Pinax to HA concepts |

**Recommendation:** ESP-IDF in C/C++ (PlatformIO optional for project management), with
Pinax Core portable C/C++ that also compiles on Linux for host-side tests and the future
Linux target. Reuse permissively licensed (e.g. MIT) community panel/touch drivers where
their license allows, keeping license notices.

## 9. Bring-up checklist

1. Power latch, serial console over USB-C (CH343).
2. Display: detect controller, full refresh, partial refresh, 4-gray ramp, rotations.
3. Touch and buttons, including wake from deep sleep.
4. microSD mount and shared-bus arbitration.
5. PDM microphone capture to WAV; confirm no buzzer output by default.
6. Sensors: SHT40, RTC, BQ27220.
7. Wi-Fi connect, HTTP to a local Hermes host, auth with session token.
8. Deep sleep current measurement on battery.

## 10. Open-source firmware, drivers, and UI: what Pinax can reuse

Survey date: 2026-12-25. Licenses were read from each repository's license file and the
GitHub license metadata. "Safe to reuse" means the license is permissive and compatible
with Pinax's MIT license, provided the original copyright and license notice are kept.

### 10.1 Seeed Studio sources

| Source | What it contains | License | Pinax use |
|---|---|---|---|
| [Seeed-Projects/OSHW-reTerminal-Sticky](https://github.com/Seeed-Projects/OSHW-reTerminal-Sticky) (commit `7b47ebe`) | Official open-source hardware/software repository for the Sticky: schematic PDF and 3D model under `hardware/`; ESP-IDF v5.4 driver components under `examples/esp-idf/components/` (`seeed_epaper` with `driver/ssd1677.c`, `driver/ssd2677.c`, `driver/uc8179.c` and runtime controller detection; `gt911` touch; `bq27220` fuel gauge; `pcf8563` RTC; `button`); two complete examples, `peripherals` (one demo per peripheral, including the PDM microphone through the ESP-IDF `driver/i2s_pdm.h` API at 16 kHz) and `dashboard` (six-page e-paper application with a shared status bar, canvas, fonts, buttons, touch, microSD note page, deep sleep with page restore); official pin map in `pin_config.h` | **MIT** (repository `LICENSE`, "Copyright (c) 2026 Seeed Studio") | **Reuse directly.** Primary reference for the Sticky HAL: panel driver with SSD1677/SSD2677 detection, touch, buttons, mic, SD, power latch. Keep the MIT notice for any copied files. |
| `examples/esp-idf/components/button/` inside the repository above | Vendored Espressif `espressif/button` 4.1.6 with a small Sticky patch | **Apache-2.0** (`license.txt`) | Safe to reuse; keep the Apache-2.0 notice. Prefer depending on the Espressif component registry version. |
| [Seeed-Projects/reterminal-sticky-playground-registry](https://github.com/Seeed-Projects/reterminal-sticky-playground-registry) | Catalog of community firmware packages and the official factory firmware entry (`firmwares/sticky-factory`). The registry README says it is being retired in favor of the Sticky website submission form | **MIT** | Reference only (catalog of alternatives and their declared licenses). |
| Official factory firmware binaries (`firmware/` catalog in OSHW-reTerminal-Sticky, releases v0.2.1 to v1.2.0) | Prebuilt merged flash images of the stock firmware only | Distributed as binaries; **no stock application source** is published in the repository | **Not reusable as code.** Pinax replaces the stock firmware entirely. Restore uses Seeed's published image (README.md, "Restore stock firmware"); Pinax does not keep a local backup of the stock firmware. |
| Stock phone-app / cloud onboarding (vendor app login used to put the device online) | Closed-source app and cloud service | Proprietary | **Intentionally replaced** by Pinax zero-cloud provisioning: USB-C serial JSON or the local `Pinax-Setup` access point at `192.168.4.1` (SPEC.md §5). No vendor account, app, or internet is required. |
| [Seeed-Studio/Seeed_GFX](https://github.com/Seeed-Studio/Seeed_GFX) | Arduino/PlatformIO graphics library for Seeed displays (TFT_eSPI derivative) | GitHub reports "Other" (NOASSERTION); `license.txt` carries the upstream notices and an MIT license statement | Usable with notice retention, but **not needed**: it targets Arduino, while Pinax uses ESP-IDF and the `seeed_epaper` component. |
| [Seeed-Studio/Seeed_GFX2](https://github.com/Seeed-Studio/Seeed_GFX2) | Newer Seeed graphics library | GitHub reports "Other" (NOASSERTION); `LICENSE` contains an MIT license text, "Copyright (c) 2026 Seeed Studio" | Same as above: not needed for the ESP-IDF target. |
| [Seeed-Projects/OSHW-reTerminal-Series-E-D](https://github.com/Seeed-Projects/OSHW-reTerminal-Series-E-D) | Open hardware/software for the reTerminal E1001/E1002 and related e-paper products | **MIT** | Reference only. Those boards are different hardware; do not assume the Sticky pin map. |

Panel detection confirmed in Seeed's own driver (`seeed_epaper/epaper_panel.c`,
`resolve_panel_model`): reset the panel, write command `0x70`, read one byte; `0x07`
selects SSD2677, any other value selects SSD1677, and a failed read aborts initialization.
This matches §4.

### 10.2 Community Sticky firmware (reference for UI and reader design)

| Project | Purpose | License | Pinax use |
|---|---|---|---|
| [FaiyuetCik/EasyREAD](https://github.com/FaiyuetCik/EasyREAD) | Offline EPUB reader for the Sticky | MIT | Reference for reader layout ideas; review before copying any code |
| [crosspoint-reader/crosspoint-reader](https://github.com/crosspoint-reader/crosspoint-reader) | Open-source e-reader firmware | MIT | Reference for reader layout ideas |
| [Sticky-OS/sticky-os](https://github.com/Sticky-OS/sticky-os) | Multi-app firmware including books | MIT | Reference |
| [limengdu/reTerminal_Sticky_Bunny](https://github.com/limengdu/reTerminal_Sticky_Bunny) | ESP-IDF + PlatformIO app suite | MIT | Reference for PlatformIO + ESP-IDF project layout |
| [bigbag/papyrix-reader](https://github.com/bigbag/papyrix-reader) | E-paper reader with EPUB/FB2/MD/TXT support | **MIT + NO CLAUDE (MITNC-1.0)**, not plain MIT | **Do not copy code** into Pinax; the added restriction is not compatible with plain MIT reuse |

### 10.3 Decision

Pinax is custom firmware from day one. It builds on Seeed's MIT ESP-IDF drivers and pin
map from OSHW-reTerminal-Sticky, keeps the stock firmware's simple page-and-status-bar
look as a design reference only, and replaces the stock app/cloud onboarding with local
USB-C or `Pinax-Setup` provisioning. No stock binary, vendor app, or cloud service is part
of Pinax.
