# Pinax Core Architecture & Requirements Specification

Status: draft specification. A firmware scaffold lives under `firmware/` and the host provisioning tool under `tools/`; device behavior is not implemented yet.
Scope: a generic physical Hermes companion. Reference Target #1 is the Seeed Studio
reTerminal Sticky (see [HARDWARE-STICKY.md](HARDWARE-STICKY.md)).

Verification note: Hermes endpoint details in this document were checked against the
upstream `NousResearch/hermes-agent` source on `main` (commit `2f8381f`, 2026-12-23).
Anything not confirmed there is marked **TBD pending local Hermes version check**.

---

## 1. Goals

1. Let a person interact with a local Hermes agent from a small physical device: send a
   prompt (typed, preset, or spoken), read the answer, and continue the conversation.
2. Make the Hermes **Kanban** board a first-class screen: view, filter, move cards, mark
   done, and (later) create and edit cards. See [KANBAN-SPEC.md](KANBAN-SPEC.md).
3. Work entirely on the local network with no cloud account, no vendor portal, and no
   internet connection.
4. Support one core codebase across several hardware targets through HAL interfaces.
5. Be quiet by default and degrade gracefully when Hermes is unreachable.
6. Provide a path to Tailscale/Headscale reachability beyond the LAN. See
   [TAILSCALE-DESIGN.md](TAILSCALE-DESIGN.md).
7. Double as an offline **ebook reader** for plain-text, Markdown, and EPUB books, with
   no network required. See [EBOOK-SPEC.md](EBOOK-SPEC.md).

## 2. Non-goals

- Cloud relays, Nous Portal sign-in, or any hosted account requirement.
- Telegram, Discord, or other chat-platform bridges.
- Running an LLM or speech recognition on the ESP32-S3 itself. Speech-to-text and agent
  work happen on the Hermes host.
- Audio playback of spoken replies on the Sticky: it has a passive buzzer only, no speaker.
- Standard Bluetooth audio (A2DP/HFP): the ESP32-S3 has BLE 5.0 only, no Classic Bluetooth.
- Replacing the Hermes Desktop/Webapp UI. Pinax is a companion, not a full dashboard.

---

## 3. Layered architecture

```mermaid
flowchart TB
    subgraph APP["Application (Pinax Core)"]
        SM["Screen state machine"]
        SESS["Conversation session manager"]
        KAN["Kanban client (live API)"]
        Q["Offline outbox queue"]
        CFG["Config / provisioning store"]
    end
    subgraph PROTO["Protocol clients (Pinax Core)"]
        HC["Hermes HTTP/WS client<br/>auth, JSON, streaming"]
        BR["Bridge framing (BLE GATT)"]
    end
    subgraph HALI["HAL interfaces"]
        D["Display"]
        I["Input"]
        A["Audio-In"]
        T["Transport"]
        P["Power"]
        S["Storage"]
    end
    subgraph TGT["Target implementation (targets/sticky, ...)"]
        TD["Panel driver (SSD1677 / SSD2677)"]
        TI["Buttons, touch, BLE HID"]
        TA["PDM mic"]
        TT["Wi-Fi, BLE"]
        TP["Battery, charger, sleep"]
    end
    APP --> PROTO --> HALI --> TGT
```

### 3.1 Pinax Core responsibilities

- Own all UX state and screen rendering logic (layout in a target-independent framebuffer
  model with 1-bit and 4-gray modes).
- Own the Hermes protocol clients, authentication header construction, JSON parsing,
  retries, and the offline outbox.
- Own the Kanban model for the live board view. Kanban is live-only: no offline
  Kanban cache and no offline Kanban edit queue.
- Never reference pins, controllers, or vendor SDK types.

### 3.2 HAL interfaces

#### Display HAL

| Capability | Requirement |
|---|---|
| Geometry | Report width, height, supported rotations (0/90/180/270), color depth (1-bit, 4-gray) |
| Full refresh | Clear ghosting; used on screen changes and after N partial refreshes |
| Partial refresh | Fast update of a region (status bar, selection highlight, transcript append) |
| Grayscale | 4-level grayscale where the panel supports it (Sticky: yes) |
| Busy/idle | Non-blocking refresh with completion callback so input stays responsive |
| Power | Panel sleep / power-off when idle (e-ink retains the image without power) |
| Controller | Target hides controller revisions; core only sees capabilities |

Refresh policy (core): partial refresh for incremental updates; automatic full refresh
after a configurable number of partials (default 10) or on navigation between screens.

#### Input HAL

- Physical buttons with events: press, release, long-press, repeat. Sticky: AI/OK, Up, Down.
- Capacitive touch: tap, long-press, swipe (up/down/left/right) with coordinates mapped to
  the current rotation. Sticky: GT911.
- Optional BLE HID keyboard (Phase 2): key events delivered as text input plus navigation keys.
- Reset is a hardware function and is not exposed to core.

#### Audio-In HAL

- Capture from PDM or I2S microphone as 16-bit PCM mono (target sample rate 16 kHz).
- Modes: push-to-talk (hold AI button or on-screen button) and optional VAD auto-stop.
- Framing: core requests either a complete clip (WAV container, for one-shot upload) or
  chunked PCM. Opus encoding on the device is optional and only required for the BLE bridge
  path if bandwidth requires it (see TAILSCALE-DESIGN.md); WAV/PCM is the LAN default.

#### Transport HAL

| Transport | Phase | Notes |
|---|---|---|
| Wi-Fi LAN HTTP/WS | 1 | Primary. Plain HTTP on a trusted LAN; optional HTTPS via a local reverse proxy (**TBD pending local Hermes version check** for TLS setup) |
| BLE 5.0 GATT relay | 3 | Device is a GATT peripheral/central to a phone bridge app; see TAILSCALE-DESIGN.md |
| VPN / Tailscale path | 1–3 | Tier 1 is transparent (subnet router); Tier 3b native on Linux targets |

The Transport HAL exposes: connect, request (method, path, headers, body) → response,
streaming response callback, WebSocket open/send/receive, reachability state.

#### Power HAL

- Report power source (USB vs battery), battery percentage, charging state.
- Modes: **docked** (USB-C, always-on, Wi-Fi connected, periodic polling) and **battery**
  (radio off between interactions, light sleep between inputs, deep sleep after idle timeout,
  wake on button/touch).
- Expose idle timers to core; core decides when the UI may go idle.

#### Storage & Clock

- Key-value store for config and credentials (NVS on ESP32).
- File storage: the microSD card is the primary store for offline Ebook Reader books
  (`/sdcard/books/`, and later cached articles), with internal LittleFS flash as the
  fallback when no card is inserted (EBOOK-SPEC.md §3). Kanban is live-only and is not
  cached to storage.
- Wall clock (RTC where available) for timestamps and "last updated" display.

---

## 4. Direct local Wi-Fi LAN Hermes protocol

### 4.1 Hermes services Pinax uses

Hermes exposes more than one local HTTP service. Pinax uses two:

| Service | Default port | Used for | Auth |
|---|---|---|---|
| Dashboard / Webapp backend (`hermes dashboard`, `hermes serve`, `hermes webapp`) | `9119` for the dashboard backend in source; the Webapp docs use `9120`. **Port is configurable on the device.** | Kanban plugin API `/api/plugins/kanban/...`, speech-to-text `/api/audio/transcribe`, `/api/status` | Loopback needs none; a LAN bind requires a registered provider: `session-token`, `basic`, or self-hosted OIDC |
| Gateway API server (OpenAI-compatible) | `8642` (`API_SERVER_PORT`) | Chat: `/v1/responses`, `/v1/chat/completions`, `/v1/runs`, `/v1/health`, `/v1/models` | `Authorization: Bearer <API_SERVER_KEY>` |

The API server must be enabled on the Hermes host (`API_SERVER_KEY` set). Whether the API
server is reachable from other LAN hosts by default (bind address) is
**TBD pending local Hermes version check**.

### 4.2 Authentication (zero internet)

Pinax stores credentials per Hermes host and never sends them anywhere else.

1. **Session token (preferred for the dashboard backend).** Provision
   `HERMES_DASHBOARD_SESSION_TOKEN` on the Hermes host. The device sends
   `Authorization: Bearer <token>`. This provider is non-interactive: no login page,
   cookies, or refresh; rotation means changing the token on the host. WebSocket upgrades
   carry the credential as `?token=`.
2. **Basic auth.** `hermes webapp password --username <name>` style local credentials,
   sent as `Authorization: Basic <base64(user:pass)>`. Exact header handling for
   non-browser clients is **TBD pending local Hermes version check**.
3. **Self-hosted OIDC.** Possible but interactive/browser-oriented; not a Phase 1 target for
   a microcontroller. Pinax may instead be given a token issued for devices.
   **TBD pending local Hermes version check.**
4. **API server key.** `Authorization: Bearer <API_SERVER_KEY>` for `/v1/*`.

Nous Portal OAuth is explicitly not used.

Host setup sketch (placeholders only):

```bash
# On the Hermes host: bind the dashboard/webapp to the LAN and provision a session token
export HERMES_DASHBOARD_SESSION_TOKEN="<long-random-token>"
hermes webapp --host 0.0.0.0 --port 9120 --no-open
# Enable the OpenAI-compatible API server with its own key
export API_SERVER_KEY="<long-random-key>"
```

The exact flags for LAN binding are **TBD pending local Hermes version check**. Keep the
Hermes ports on the LAN/tailnet only; never port-forward them to the public internet.

### 4.3 Host configuration on the device

Per host entry:

| Field | Example |
|---|---|
| `name` | `home-hermes` |
| `host` | `<hermes-host>` or `hermes.example.lan` |
| `dashboard_port` | `9120` |
| `api_port` | `8642` |
| `dashboard_auth` | `session-token` / `basic` |
| `dashboard_credential` | stored in NVS |
| `api_key` | stored in NVS |
| `profile` | optional Hermes profile prefix (`/p/<profile>/...` on the API server when profile multiplexing is enabled) |

### 4.4 Reachability check

- `GET /api/status` on the dashboard backend, and `GET /v1/health` on the API server.
- Run at boot, on wake, before flushing the outbox, and periodically in docked mode.
- Result drives the status indicator on screen (see 6.4).

### 4.5 Conversational prompt and response

Request (API server, OpenAI Responses-style):

```http
POST /v1/responses HTTP/1.1
Host: <hermes-host>:8642
Authorization: Bearer <API_SERVER_KEY>
Content-Type: application/json

{"model": "hermes-agent", "input": "What is on the kanban board today?"}
```

Alternative: `POST /v1/chat/completions` with `messages`.

Response handling on the device:

- **Streaming:** if the chosen endpoint streams server-sent events, the device appends text
  as it arrives and refreshes the transcript region partially at a limited rate (e-ink
  cannot keep up with token-rate updates; coalesce to at most one partial refresh every
  ~1–2 s). Streaming support and event format for Pinax's chosen endpoint:
  **TBD pending local Hermes version check**.
- **Non-streaming / polling fallback:** send the request, show "Thinking…" with an animated
  status glyph updated by partial refresh, and wait for the full JSON response. For
  long-running agent work, `POST /v1/runs` + `GET /v1/runs/{run_id}` /
  `GET /v1/runs/{run_id}/events` exist on the API server and may be used to poll progress
  (**TBD pending local Hermes version check** for payload shapes).
- **Session continuity:** keep conversation context across turns. Options: resend prior
  turns, or use the API server sessions API (`/api/sessions`,
  `/api/sessions/{session_id}/chat`, `/api/sessions/{session_id}/chat/stream`).
  Chosen mechanism: **TBD pending local Hermes version check**.
- **Timeouts:** configurable; default 120 s for a full agent turn. On timeout the prompt
  stays in the transcript marked "no reply yet" and can be retried.

Response formatting for e-ink:

- Render Markdown minimally: headings bold, lists, code blocks in a monospace font, links as
  text. Strip images and render a placeholder.
- Keep a short display summary at the top when the reply is long; the full reply is
  scrollable with Up/Down (or swipe).
- Optional prompt prefix configured on the device, e.g. "Answer concisely for a small
  e-ink screen", so replies suit the display. Off by default.

### 4.6 Voice push-to-talk pipeline

```mermaid
sequenceDiagram
    participant U as User
    participant P as Pinax device
    participant D as Hermes dashboard backend
    participant A as Hermes API server
    U->>P: Hold AI button (push-to-talk)
    P->>P: Capture PDM mic → 16 kHz PCM → WAV in PSRAM
    P-->>U: Screen shows "Listening…" (silent)
    U->>P: Release button
    P->>D: POST /api/audio/transcribe {data_url: "data:audio/wav;base64,..."}
    D-->>P: {ok, transcript, provider}
    P-->>U: Show transcript for confirmation (optional)
    P->>A: POST /v1/responses {input: transcript}
    A-->>P: Agent reply
    P-->>U: Render reply on e-ink (scroll with Up/Down)
```

- Transcription endpoint (verified in source): `POST /api/audio/transcribe` on the
  dashboard backend. Body: `{"data_url": "data:<mime>;base64,<audio>", "mime_type": "<mime>"}`;
  the payload must be a base64 data URL. Response: `{"ok": true, "transcript": "...", "provider": "..."}`.
  An empty transcript means no speech was detected. Upload size limit applies (413 when
  exceeded). Which MIME types the host decoder accepts (e.g. `audio/wav`) is
  **TBD pending local Hermes version check**.
- Streaming alternative: WebSocket `/api/audio/transcribe-stream` (client sends
  `{"sample_rate": N}`, then binary s16le mono PCM frames, then `{"eos": true}`; server
  returns partial and final transcripts). It requires a socket ticket minted for that
  stream, so it is deferred: **TBD pending local Hermes version check**.
- Recording limits: default max 30 s per utterance (16 kHz, 16-bit mono ≈ 960 KB), buffered
  in PSRAM.
- Confirmation: optional "send / edit / cancel" step after transcription (default on).
- Agent-side: the transcript is sent as a normal chat turn. Hermes may also act on Kanban
  requests phrased in natural language ("add a card …"), which gives voice card creation
  without a dedicated endpoint.

### 4.7 Multi-agent / multi-host switching

- The device stores a list of Hermes hosts (4.3) and one active host.
- Switching: Settings → Hermes hosts, or a long-press shortcut on the Home screen.
- Each host keeps its own conversation session and active Kanban board selection.
- Profiles on one host: if Hermes multiplexes profiles under `/p/<profile>/` on the API
  server, a host entry may pin a profile. Kanban boards are selected with the `board`
  query parameter (see KANBAN-SPEC.md).

### 4.8 Quiet-home defaults

- The buzzer (Sticky: GPIO48 PWM passive buzzer) is **disabled by default**. No boot chime,
  no notification tones, no error beeps.
- All status feedback is visual: status bar icons and short text on e-ink
  (e.g. listening, sending, thinking, offline, queued).
- Settings may opt in to buzzer tones or (future hardware) haptics; opt-in persists per device.
- Microphone is only powered while recording (Sticky mic load switch), and the screen shows
  a clear "Listening…" indicator whenever it is on.

### 4.9 Offline queue and graceful degradation

- **Outbox (chat prompts only):** prompts made while the host is unreachable are stored in
  a persistent FIFO outbox with timestamps. Kanban is live-only: Kanban card changes are
  never queued offline (KANBAN-SPEC.md §6).
- **Flush:** on reconnect, replay in order; stop and surface an error on the first rejected
  item rather than dropping it silently.
- **Chat prompts** are not auto-sent after a long delay without showing them first
  (configurable; default: ask on screen before sending prompts older than 10 minutes).
- **Reads:** show the cached conversation with a "last updated" time and an offline badge.
  The Kanban screen shows "Offline" when the host is unreachable.
- **Wi-Fi loss:** retry with exponential backoff; in battery mode, stop retrying and wait for
  the next user interaction to save power.

---

## 5. Provisioning

Zero-cloud provisioning: no vendor app, no account, no internet.

1. First boot without stored configuration shows the setup screen. Options:
   - **USB-C serial (primary):** the host tool `tools/pinax-provision.py config` sends one
     line `PINAX_SET_CONFIG {json}` over the USB-C serial port. The device validates the
     JSON, stores it in NVS, and replies `PINAX_OK` or `PINAX_ERR <reason>`.
   - **Local setup access point:** the device starts an open AP named `Pinax-Setup` and
     serves a small setup page at `http://192.168.4.1` in any browser. The AP stops as
     soon as configuration is saved.
   - microSD file `pinax-config.json` (removed after import).
   - BLE provisioning from a phone (Phase 2/3).
   Configuration JSON fields: `ssid`, `password`, `hermes_url` (for example
   `http://<hermes-host>:9119`), optional `api_url`, `device_name`, `timezone`.
   Secrets are never echoed back over serial or shown on the setup page.
2. Setup collects: Wi-Fi SSID/password, Hermes host address and ports, dashboard credential,
   API server key, device name, time zone.
3. Credentials are stored in NVS (flash encryption recommended where supported) and never
   displayed in full after entry.

---

## 6. UX & screens

Target display for layout: 800×480, 4-gray. Layouts scale to other sizes through the
Display HAL.

### 6.1 Navigation model

- Screens: **Home**, **Conversation**, **Kanban**, **Status/Settings**, **Reader**
  (library and reading screens, see [EBOOK-SPEC.md](EBOOK-SPEC.md)).
- Modes: **Kanban / Hermes** mode (Home, Conversation, Kanban, Settings) and **Reader**
  mode. A long-press of OK (AI button, at least 1.5 s) switches between the two modes.
- Touch: tap targets, swipe left/right between top-level screens.
- Buttons: AI/OK = primary action (select / push-to-talk hold); Up/Down = scroll or move
  selection; long-press AI = back to Home.

### 6.2 Home / Quick Prompt

- Large clock and date (RTC), connection status, active Hermes host name.
- Quick actions: **Talk** (push-to-talk), **Type** (BLE keyboard or on-screen keyboard),
  **Kanban**, **Presets**.
- Preset prompts: user-configurable list (e.g. "Summarize my kanban board", "What changed
  today?").
- Last reply preview (first lines), tap to open Conversation.

### 6.3 Active Conversation

- Scrollable transcript, newest at bottom; user turns and Hermes turns visually distinct
  (Hermes turns indented with a left rule).
- Page indicator ("3/7") and Up/Down scrolling by page.
- Input bar at bottom: Talk, Type, Presets.
- Queued/unsent turns marked with an icon.

### 6.4 Kanban Board

See [KANBAN-SPEC.md](KANBAN-SPEC.md).

### 6.5 Status / Sensors / Settings

- Connection: Wi-Fi SSID, signal, IP (shown only on device), active transport (LAN / bridge).
- Hermes hosts: list, active host, reachability of dashboard backend and API server,
  auth status (ok / 401).
- Kanban: active board, last sync time, cache size, pending changes.
- Power: source, battery %, charging, power mode (docked / battery), sleep timeouts.
- Device: firmware version, **display controller detected (SSD1677 / SSD2677)**, microSD
  present, temperature/humidity (SHT40), free memory.
- Sound: buzzer **off** by default; opt-in toggle and volume.
- Display: rotation, partial-refresh limit before full refresh.

### 6.6 Status indicator vocabulary (visual)

| State | Indicator |
|---|---|
| Connected, idle | filled dot |
| Listening (mic on) | filled circle + "Listening…" |
| Thinking / waiting | pulsing half-tone glyph (partial refresh) |
| Offline | hollow dot + "Offline" |
| Outbox pending | small counter badge |
| Auth error | "!" + "Check credentials" |

---

## 7. Requirements summary

| ID | Requirement | Phase |
|---|---|---|
| R1 | Connect to a local Hermes host over Wi-Fi LAN with session-token or basic auth, no internet | 1 |
| R2 | Send text prompts and display replies, scrollable | 1 |
| R3 | View Kanban board, columns, card details | 1 |
| R4 | Move Kanban cards between columns and mark done | 1 |
| R5 | Offline cache of the last conversation; Kanban is live-only (no offline Kanban cache or edit queue) | 1 |
| R6 | Buzzer muted by default; visual status feedback | 1 |
| R7 | Support both Sticky display controllers | 1 |
| R8 | Docked always-on and battery deep-sleep modes | 1 |
| R9 | Push-to-talk voice via Hermes transcription | 2 |
| R10 | Create/edit Kanban cards, comments | 2 |
| R11 | BLE HID keyboard input | 2 |
| R12 | Offline outbox with replay | 2 |
| R13 | Multiple Hermes hosts, switchable | 2 |
| R14 | BLE GATT phone bridge for tailnet roaming | 3 |
| R15 | Second hardware target (Linux SBC + e-ink) with native Tailscale/Headscale | 3 |
| R16 | Zero-cloud provisioning over USB-C serial JSON and the local `Pinax-Setup` AP | 1 |
| R17 | Offline ebook reader: TXT/Markdown/prepared EPUB, microSD `/sdcard/books/` primary with LittleFS fallback, NVS bookmarks, Wi-Fi off | 1 |

---

## 8. Phased build plan

### Phase 1 — Wi-Fi LAN + Chat + Kanban view/move (Sticky)

- Target bring-up: power latch, display driver with SSD1677/SSD2677 detection, touch,
  buttons, RTC, battery gauge.
- Wi-Fi provisioning and Hermes host configuration.
- Hermes client: reachability, `/v1/responses` chat, Kanban `GET /board`,
  `GET /tasks/{id}`, `PATCH /tasks/{id}` for status moves.
- Screens: Home, Conversation, Kanban, Settings.
- Kanban live view and card moves directly against the live Kanban API (no offline Kanban cache).
- Quiet defaults.
- Offline ebook reader mode (EBOOK-SPEC.md): library on microSD with flash fallback.

### Phase 2 — Voice + Kanban editing + keyboard

- PDM capture, WAV upload to `/api/audio/transcribe`, confirmation step.
- Kanban create (`POST /tasks`), edit title/body, comments.
- BLE HID keyboard support.
- Persistent outbox and replay; multiple Hermes hosts.

### Phase 3 — Roaming and more hardware

- BLE 5.0 GATT phone bridge that forwards Pinax requests over the phone's
  Tailscale/Headscale connection.
- Second target: Linux SBC (e.g. Raspberry Pi Zero 2 W) + e-ink HAT running Pinax Core with
  native Tailscale/Headscale.
- Evaluate experimental native MCU Tailscale clients (see TAILSCALE-DESIGN.md).
