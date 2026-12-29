# Pinax

> He wrote signs upon a folded tablet (*pinax*), that the bearer might show it and be known.
>
> — after Homer, *Iliad*, Book VI (c. 750 BC)

**Pinax** (ancient Greek *πίναξ*, a small portable writing tablet hung on a wall) is a
**local-first physical companion firmware and protocol for interacting with Hermes agents**.

A Pinax device is a small, always-visible screen you can talk to: it joins your Wi-Fi,
connects to Hermes on the LAN, lets you pick any Hermes agent, sends a push-to-talk voice
turn, shows the reply as text, and shows the Hermes **Kanban** board read-only — without a
cloud account, a vendor portal, or an internet connection.

Reference Target #1 is the **Seeed Studio reTerminal Sticky** (SKU `100056818`): an
ESP32-S3 magnetic ePaper note display with a 3.97" 800×480 4-gray touch screen, three
buttons, and a PDM microphone. Pinax itself is hardware-abstracted, so the same core and
protocol can run on other e-ink or small-screen devices later.

> Status: **specification + firmware scaffold.** This repository holds the design
> documents, a PlatformIO/ESP-IDF firmware scaffold under [`firmware/`](firmware/), and the
> zero-cloud host tool [`tools/pinax-provision.py`](tools/pinax-provision.py). Device
> behavior (display, networking, voice, Kanban view) is stubbed and not implemented yet.
> Phase 1 is the MVP in [docs/SPEC.md](docs/SPEC.md) §8. The offline ebook reader is a
> later phase.

## Design philosophy

- **Local-first, zero cloud.** Pinax talks directly to a local Hermes instance over the
  Wi-Fi LAN. No Nous Portal, no hosted relay, no Telegram/Discord, no internet needed.
- **Hardware-abstracted.** `Pinax Core` defines display, input, audio-in, transport and
  power interfaces; each device lives under `targets/` and implements them.
- **Quiet by default.** A quiet home comes first: buzzers and chimes are **muted by
  default**, and feedback is visual on the e-ink screen. Tones and haptics are opt-in.
- **Graceful offline.** If Hermes or Wi-Fi is unreachable, Pinax shows **Offline** and
  keeps the last reply on screen. Phase 1 does not queue prompts for later replay. The
  Kanban board is **live-only** and **read-only** in Phase 1.
- **Offline ebook reader.** Specified in [docs/EBOOK-SPEC.md](docs/EBOOK-SPEC.md) for a
  later phase. It is not part of the Phase 1 MVP.
- **Custom firmware, zero cloud.** Pinax replaces the stock firmware and its app/cloud
  login. Setup happens over USB-C serial or the local `Pinax-Setup` access point
  (`192.168.4.1`). Seeed's MIT-licensed drivers are the hardware reference; see
  [docs/HARDWARE-STICKY.md](docs/HARDWARE-STICKY.md) §10.
- **Hermes-native.** Uses Hermes's own HTTP APIs (dashboard/webapp backend for Kanban and
  transcription, the OpenAI-compatible API server for chat) rather than screen scraping.

## Architecture

```mermaid
flowchart LR
    subgraph Device["Pinax device (e.g. reTerminal Sticky)"]
        UI["Screens / UX<br/>Home · Agents · Conversation · Kanban · Settings"]
        CORE["Pinax Core<br/>protocol client · agent picker · session"]
        HAL["HAL<br/>Display · Input · Audio-In · Transport · Power"]
        UI --> CORE --> HAL
    end

    subgraph T["Transports"]
        WIFI["Wi-Fi LAN<br/>HTTP / WebSocket"]
        BLE["BLE 5.0 GATT<br/>phone bridge (later phase)"]
        VPN["Tailscale/Headscale path<br/>(later phase)"]
    end

    subgraph H["Local Hermes host"]
        DASH["Dashboard / Webapp backend<br/>/api/profiles · /api/audio/transcribe<br/>/api/plugins/kanban/board"]
        API["API server<br/>/api/sessions · /p/&lt;profile&gt;/…"]
        DB[("~/.hermes/kanban.db")]
        DASH --- DB
    end

    HAL --> WIFI --> DASH
    WIFI --> API
    HAL --> BLE --> VPN --> DASH
```

## Documentation

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | Core architecture and requirements: Phase 1 MVP (Wi-Fi, agent picker, voice, read-only Kanban), HALs, Hermes protocol verified from upstream source, UX screens, later phases |
| [docs/KANBAN-SPEC.md](docs/KANBAN-SPEC.md) | Hermes Kanban: verified upstream data model and API endpoints; Phase 1 is a read-only live view |
| [docs/EBOOK-SPEC.md](docs/EBOOK-SPEC.md) | Offline Ebook Reader mode (later phase): book formats, storage, layout, controls, bookmarks |
| [docs/TAILSCALE-DESIGN.md](docs/TAILSCALE-DESIGN.md) | Tailscale/Headscale connectivity analysis and 3-tier design, including the BLE phone bridge GATT design |
| [docs/HARDWARE-STICKY.md](docs/HARDWARE-STICKY.md) | Reference Target #1: reTerminal Sticky hardware details, pin map, display controller revisions, firmware stack, power modes |
| [AGENTS.md](AGENTS.md) | Repository conventions for contributors and autonomous development agents |

## Repository layout

```
docs/                   Specifications
firmware/               PlatformIO (ESP-IDF) firmware scaffold
  platformio.ini        env reterminal-sticky (ESP32-S3, 32 MB flash, octal PSRAM)
  partitions.csv        nvs, dual OTA app slots, LittleFS
  include/pinax_hal.h   Pinax Core HAL: Display, Input, Audio-In, Storage, Transport, Power
  src/main.cpp          Entry point
  src/hal/              reTerminal Sticky target (pins, SSD1677/SSD2677 detect stub, muted buzzer)
  src/ui/               Screens: Home/Kanban, Voice PTT, Ebook Reader, Setup AP
  src/net/              Zero-cloud provisioning contract, Hermes client contract
  src/reader/           Offline Ebook Reader pagination and NVS bookmark skeleton
tools/pinax-provision.py  USB-C provisioning, EPUB preparation, book staging
tests/                  pytest suite for the host tool
```

## Quickstart

Build the firmware scaffold (requires PlatformIO with the ESP-IDF framework):

```bash
cd firmware
pio run -e reterminal-sticky
pio run -e reterminal-sticky -t upload --upload-port /dev/ttyACM0
```

Configure the device over USB-C (zero cloud, no app, no account):

```bash
python3 tools/pinax-provision.py config --ssid <wifi-name> --password <wifi-password> \
    --hermes-url http://<hermes-host>:9119 --port /dev/ttyACM0
# Add --dry-run to validate and print without opening the serial port.
```

Run the host tests:

```bash
python3 -m pytest -q
```

## Connecting to Hermes (summary)

- **Agent list, Kanban view, speech-to-text:** the Hermes dashboard/webapp backend
  (`GET /api/profiles`, `GET /api/plugins/kanban/board`, `POST /api/audio/transcribe`).
  Phase 1 auth is the `session-token` provider (`HERMES_DASHBOARD_SESSION_TOKEN`, sent as
  `Authorization: Bearer <token>`). `GET /api/status` needs no token.
- **Chat:** the Hermes gateway **API server** (default port `8642`), authenticated with
  `API_SERVER_KEY`. Pick a profile, then `POST /api/sessions` and
  `POST /api/sessions/{session_id}/chat`. A non-default profile is addressed as
  `/p/<profile>/...` when profile multiplexing is enabled. `GET /v1/models` does not list
  profiles.

## Restore stock firmware

Seeed publishes the official reTerminal Sticky factory image. Use that image; this
repository does not keep a copy of the stock firmware.

1. Download the current merged image and checksums from Seeed's release
   [firmware-official-v1.2.0](https://github.com/Seeed-Projects/OSHW-reTerminal-Sticky/releases/tag/firmware-official-v1.2.0)
   (`reterminal_sticky_1_2_0.bin`, SHA-256
   `5cd55031ddee26cf32ed9e01dd89ed8d820bdbfe752d0140b136177fab26a2a2`). Catalog and
   flashing notes:
   [firmware/README.md](https://github.com/Seeed-Projects/OSHW-reTerminal-Sticky/blob/main/firmware/README.md).
   Browser flasher:
   [Official Firmware](https://www.seeedstudio.com/sticky/playground/official-firmware/).
2. Check the download: `shasum -a 256 -c SHA256SUMS.txt` (the sums file is on the same
   release).
3. Connect the Sticky with a USB-C data cable. If the serial port does not appear, enter
   the ROM bootloader: hold the AI/OK button, tap Reset (or reconnect USB), then release
   AI/OK.
4. Erase, then write the merged image at offset `0x0` (Seeed's documented `esptool.py`
   command; replace `PORT` with the serial device, for example `/dev/ttyACM0`):

```bash
esptool.py --chip esp32s3 -p PORT erase_flash
esptool.py --chip esp32s3 -p PORT -b 460800 \
  --before default_reset --after hard_reset \
  write_flash --flash_mode dio --flash_size 32MB --flash_freq 80m \
  0x0 reterminal_sticky_1_2_0.bin
```

5. Verify: `esptool.py --chip esp32s3 -p PORT verify_flash 0x0 reterminal_sticky_1_2_0.bin`
   reports a match, then the stock firmware boots on the e-paper panel.

See [docs/SPEC.md](docs/SPEC.md) for details.

## License

[MIT](LICENSE)
