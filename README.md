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

> Status: **specification stage.** This repository currently holds the design documents.
> No firmware is implemented yet.

## Design philosophy

- **Local-first, zero cloud.** Pinax talks directly to a local Hermes instance over the
  Wi-Fi LAN. No Nous Portal, no hosted relay, no Telegram/Discord, no internet needed.
- **Hardware-abstracted.** `Pinax Core` defines display, input, audio-in, transport and
  power interfaces; each device lives under `targets/` and implements them.
- **Quiet by default.** A quiet home comes first: buzzers and chimes are **muted by
  default**, and feedback is visual on the e-ink screen. Tones and haptics are opt-in.
- **Graceful offline.** If Hermes or Wi-Fi is unreachable, Pinax queues outgoing prompts
  and keeps showing the last cached Kanban board and conversation.
- **Hermes-native.** Uses Hermes's own HTTP APIs (dashboard/webapp backend for Kanban and
  transcription, the OpenAI-compatible API server for chat) rather than screen scraping.

## Architecture

```mermaid
flowchart LR
    subgraph Device["Pinax device (e.g. reTerminal Sticky)"]
        UI["Screens / UX<br/>Home · Conversation · Kanban · Settings"]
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
| [docs/KANBAN-SPEC.md](docs/KANBAN-SPEC.md) | First-class Hermes Kanban support: verified upstream data model and API endpoints, e-ink Kanban UX, conflict handling, offline cache |
| [docs/TAILSCALE-DESIGN.md](docs/TAILSCALE-DESIGN.md) | Tailscale/Headscale connectivity analysis and 3-tier design, including the BLE phone bridge GATT design |
| [docs/HARDWARE-STICKY.md](docs/HARDWARE-STICKY.md) | Reference Target #1: reTerminal Sticky hardware details, pin map, display controller revisions, firmware stack, power modes |
| [AGENTS.md](AGENTS.md) | Repository conventions for contributors and autonomous development agents |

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
