# Pinax

> He wrote signs upon a folded tablet (*pinax*), that the bearer might show it and be known.
>
> — after Homer, *Iliad*, Book VI (c. 750 BC)

**Pinax** (ancient Greek *πίναξ*, a small portable writing tablet hung on a wall) is a
**local-first physical companion firmware and protocol for interacting with Hermes agents**.

A Pinax device is a small, always-visible screen you can talk or type to: it sends prompts
to a Hermes agent on your own network, shows the answer, and lets you see and manage the
Hermes **Kanban** board, all without a cloud account, a vendor portal, or an internet
connection.

Reference Target #1 is the **Seeed Studio reTerminal Sticky** (SKU `100056818`): an
ESP32-S3 magnetic ePaper note display with a 3.97" 800×480 4-gray touch screen, three
buttons, and a PDM microphone. Pinax itself is hardware-abstracted, so the same core and
protocol can run on other e-ink or small-screen devices later.

> Status: **specification + firmware scaffold.** This repository holds the design
> documents, a PlatformIO/ESP-IDF firmware scaffold under [`firmware/`](firmware/), and the
> zero-cloud host tool [`tools/pinax-provision.py`](tools/pinax-provision.py). Device
> behavior (display, networking, reader) is stubbed and not implemented yet.

## Design philosophy

- **Local-first, zero cloud.** Pinax talks directly to a local Hermes instance over the
  Wi-Fi LAN. No Nous Portal, no hosted relay, no Telegram/Discord, no internet needed.
- **Hardware-abstracted.** `Pinax Core` defines display, input, audio-in, transport and
  power interfaces; each device lives under `targets/` and implements them.
- **Quiet by default.** A quiet home comes first: buzzers and chimes are **muted by
  default**, and feedback is visual on the e-ink screen. Tones and haptics are opt-in.
- **Graceful offline.** If Hermes or Wi-Fi is unreachable, Pinax queues outgoing chat
  prompts and keeps showing the last cached conversation. The Kanban board is
  **live-only**: it is viewed and adjusted directly against the live Hermes Kanban API,
  with no offline Kanban cache or edit queue.
- **Offline ebook reader.** Pinax doubles as a pocket e-reader for plain text, Markdown,
  and prepared EPUB books, with the Wi-Fi radio off. Books live on the microSD card
  (`/sdcard/books/`) with internal flash as the fallback. See
  [docs/EBOOK-SPEC.md](docs/EBOOK-SPEC.md).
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
        UI["Screens / UX<br/>Home · Conversation · Kanban · Reader · Settings"]
        CORE["Pinax Core<br/>protocol client · offline queue · cache"]
        HAL["HAL<br/>Display · Input · Audio-In · Transport · Power"]
        UI --> CORE --> HAL
    end

    subgraph T["Transports"]
        WIFI["Wi-Fi LAN<br/>HTTP / WebSocket"]
        BLE["BLE 5.0 GATT<br/>phone bridge (Phase 3)"]
        VPN["Tailscale/Headscale path<br/>subnet router, phone bridge,<br/>or native on Linux targets"]
    end

    subgraph H["Local Hermes host"]
        DASH["Dashboard / Webapp backend<br/>/api/plugins/kanban/*<br/>/api/audio/transcribe"]
        API["API server<br/>/v1/responses · /v1/chat/completions"]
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
| [docs/SPEC.md](docs/SPEC.md) | Core architecture and requirements: device abstraction (HALs), local LAN Hermes protocol, voice pipeline, multi-host switching, offline behavior, UX screens, non-goals, phased plan |
| [docs/KANBAN-SPEC.md](docs/KANBAN-SPEC.md) | First-class Hermes Kanban support: verified upstream data model and API endpoints, e-ink Kanban UX, conflict handling, live-only behavior when the host is unreachable |
| [docs/EBOOK-SPEC.md](docs/EBOOK-SPEC.md) | Offline Ebook Reader mode: book formats, prepared-book format, microSD-primary storage with flash fallback, layout, controls, NVS bookmarks, Wi-Fi-off power behavior |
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

Prepare a book and stage it for the microSD card:

```bash
python3 tools/pinax-provision.py prepare-epub book.epub --out book.txt
python3 tools/pinax-provision.py push-book book.txt --dest /path/to/sd-card
# -> /sdcard/books/book/ on the device. Use --storage flash for /littlefs/books/.
```

Run the host tests:

```bash
python3 -m pytest -q
```

## Connecting to Hermes (summary)

- **Kanban + speech-to-text:** the Hermes dashboard/webapp backend
  (`/api/plugins/kanban/...`, `/api/audio/transcribe`). On a LAN bind it requires a local
  credential: the `session-token` provider (`HERMES_DASHBOARD_SESSION_TOKEN`, sent as
  `Authorization: Bearer <token>`), `basic` auth, or self-hosted OIDC. None of these need
  the internet.
- **Chat:** the Hermes gateway **API server** (OpenAI-compatible, default port `8642`),
  authenticated with `API_SERVER_KEY`.

See [docs/SPEC.md](docs/SPEC.md) for details.

## License

[MIT](LICENSE)
