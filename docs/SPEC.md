# Pinax Core Architecture & Requirements Specification

Status: draft specification. A firmware scaffold lives under `firmware/` and the host provisioning tool under `tools/`; device behavior is not implemented yet.
Scope: a generic physical Hermes companion. Reference Target #1 is the Seeed Studio
reTerminal Sticky (see [HARDWARE-STICKY.md](HARDWARE-STICKY.md)).

Verification note: Hermes endpoint details in this document were checked against the
upstream `NousResearch/hermes-agent` source on `main` (commit `a892beb8c6cd46b828145f73bc1285ed9da787e2`,
2026-12-29). Anything not confirmed there is marked **TBD pending local Hermes version check**.

**Phase 1 is the owner MVP:** core Wi-Fi configuration, connect to Hermes Desktop/Webapp on
the LAN, pick any Hermes agent (profile) and talk to it by voice, show the reply as text on
the e-paper, and view the Hermes Kanban board read-only. Later phases are listed in §8.

---

## 1. Goals

1. Configure Wi-Fi and the Hermes host with zero cloud, then stay connected on the LAN.
2. List the Hermes agents (profiles) on that host, let the user pick any one, and hold a
   conversation with the chosen agent.
3. Push-to-talk on the PDM microphone; speech-to-text runs on Hermes via
   `POST /api/audio/transcribe`; the agent's reply is shown as text on the e-paper.
4. View the Hermes **Kanban** board read-only. See [KANBAN-SPEC.md](KANBAN-SPEC.md).
5. Work entirely on the local network with no cloud account, no vendor portal, and no
   internet connection.
6. Support one core codebase across several hardware targets through HAL interfaces.
7. Be quiet by default and degrade gracefully when Wi-Fi or Hermes is unreachable.

Later-phase goals (not Phase 1): Kanban card moves and editing, offline ebook reader
([EBOOK-SPEC.md](EBOOK-SPEC.md)), BLE keyboard, offline outbox replay, Tailscale/Headscale
and the BLE phone bridge ([TAILSCALE-DESIGN.md](TAILSCALE-DESIGN.md)).

## 2. Non-goals

- Cloud relays, Nous Portal sign-in, or any hosted account requirement.
- Telegram, Discord, or other chat-platform bridges.
- Running an LLM or speech recognition on the ESP32-S3 itself. Speech-to-text and agent
  work happen on the Hermes host.
- Audio playback of spoken replies on the Sticky: it has a passive buzzer only, no speaker.
- Standard Bluetooth audio (A2DP/HFP): the ESP32-S3 has BLE 5.0 only, no Classic Bluetooth.
- Replacing the Hermes Desktop/Webapp UI. Pinax is a companion, not a full dashboard.
- Backing up the stock firmware on the device. Restore uses Seeed's published factory
  image (README.md, "Restore stock firmware").

---

## 3. Layered architecture

```mermaid
flowchart TB
    subgraph APP["Application (Pinax Core)"]
        SM["Screen state machine"]
        SESS["Per-agent conversation session"]
        PICK["Agent picker"]
        KAN["Kanban client (read-only live API)"]
        CFG["Config / provisioning store"]
    end
    subgraph PROTO["Protocol clients (Pinax Core)"]
        HC["Hermes HTTP client<br/>auth, JSON"]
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
        TI["Buttons, touch"]
        TA["PDM mic"]
        TT["Wi-Fi"]
        TP["Battery, charger, sleep"]
    end
    APP --> PROTO --> HALI --> TGT
```

### 3.1 Pinax Core responsibilities

- Own all UX state and screen rendering logic (layout in a target-independent framebuffer
  model with 1-bit and 4-gray modes).
- Own the Hermes protocol clients, authentication header construction, JSON parsing, and
  retries.
- Own the agent list, the chosen profile, and one conversation session id per profile.
- Own the Kanban model for the live read-only board view. Kanban is live-only: no offline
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
  the current rotation. Sticky: GT911. Touch is optional for Phase 1; buttons are required.
- BLE HID keyboard is a later phase and is not part of Phase 1.
- Reset is a hardware function and is not exposed to core.

#### Audio-In HAL

- Capture from PDM or I2S microphone as 16-bit PCM mono (target sample rate 16 kHz).
- Mode for Phase 1: push-to-talk (hold the AI button). VAD auto-stop is not required.
- Framing: core requests a complete clip as a WAV container in PSRAM for one-shot upload.

#### Transport HAL

| Transport | Phase | Notes |
|---|---|---|
| Wi-Fi LAN HTTP | 1 | Primary. Plain HTTP on a trusted LAN |
| BLE 5.0 GATT relay | later | See TAILSCALE-DESIGN.md |
| VPN / Tailscale path | later | See TAILSCALE-DESIGN.md |

The Transport HAL exposes: connect, request (method, path, headers, body) → response,
and reachability state.

#### Power HAL

- Report power source (USB vs battery), battery percentage, charging state.
- Phase 1 requires the Sticky power-hold pins at boot (HARDWARE-STICKY.md §7). Docked
  always-on and battery deep-sleep policy may land after the MVP screens work; the MVP
  must still boot on battery.
- Expose idle timers to core; core decides when the UI may go idle.

#### Storage & Clock

- Key-value store for config and credentials (NVS on ESP32), namespace `pinax_cfg`.
- File storage is not required for Phase 1. The microSD path is reserved for the later
  ebook reader (EBOOK-SPEC.md §3). Kanban is live-only and is not cached to storage.
- Wall clock (RTC where available) for timestamps and "last updated" display.

---

## 4. Direct local Wi-Fi LAN Hermes protocol

### 4.1 Hermes services Pinax uses

Hermes exposes more than one local HTTP service. Pinax uses two:

| Service | Default port | Used for | Auth |
|---|---|---|---|
| Dashboard / Webapp backend (`hermes dashboard`, default port **9119** in `hermes_cli/web_server.py` and `hermes_cli/subcommands/dashboard.py`) | `9119` (configurable on the device) | `GET /api/status`, `GET /api/profiles`, `POST /api/audio/transcribe`, Kanban `/api/plugins/kanban/...` | Loopback can use an ephemeral token; a LAN bind requires a registered provider. Phase 1 uses the `session-token` provider |
| Gateway API server (OpenAI-compatible) | `8642` (`API_SERVER_PORT`, default 8642 in `hermes_cli/service_manager.py`) | Chat sessions, `GET /v1/models`, `GET /v1/health` | `Authorization: Bearer <API_SERVER_KEY>` |

The API server must be enabled on the Hermes host (`API_SERVER_KEY` set). Profile
multiplexing (`gateway.multiplex_profiles`) must be on when more than one profile should
be reachable on the shared API server listener (`gateway/platforms/api_server.py` module
docstring). Whether a given local install already has those flags set is
**TBD pending local Hermes version check**.

### 4.2 Authentication (zero internet)

Pinax stores credentials per Hermes host and never sends them anywhere else.

1. **Dashboard session token (Phase 1).** Provision `HERMES_DASHBOARD_SESSION_TOKEN` on the
   Hermes host (`hermes_cli/web_server_session_token.py`). The dashboard accepts the token as
   `Authorization: Bearer <token>` or as the dedicated header `X-Hermes-Session-Token`
   (`hermes_cli/web_server.py` `_SESSION_HEADER_NAME`; `hermes_cli/web_server_boundary.py`
   `loopback_browser_token` checks the dedicated header first, then Bearer;
   `hermes_cli/dashboard_auth/middleware.py` `_session_token_header_session`). Pinax sends
   `Authorization: Bearer <token>` on dashboard requests. `GET /api/status` is on
   `PUBLIC_API_PATHS` and does not require the token
   (`hermes_cli/dashboard_auth/public_paths.py`).
2. **API server key.** `Authorization: Bearer <API_SERVER_KEY>` for API-server routes
   (`gateway/platforms/api_server.py` `_check_auth`). Under `/p/<profile>/`, a named profile
   uses that profile's own `API_SERVER_KEY` and fails closed if none is configured
   (`_expected_api_key`). Phase 1 stores one API key; if a named profile rejects it with 401,
   the Conversation screen shows "Check credentials".
3. **Basic auth and self-hosted OIDC** are not Phase 1 targets.

Nous Portal OAuth is explicitly not used.

Host setup sketch (placeholders only):

```bash
# On the Hermes host: bind the dashboard/webapp to the LAN and provision a session token
export HERMES_DASHBOARD_SESSION_TOKEN="<long-random-token>"
# Enable the OpenAI-compatible API server with its own key
export API_SERVER_KEY="<long-random-key>"
# Serve more than one profile on the shared API listener
# gateway.multiplex_profiles: true
```

The exact CLI flags for LAN binding are **TBD pending local Hermes version check**. Keep the
Hermes ports on the LAN only; never port-forward them to the public internet.

### 4.3 Host configuration on the device

One Hermes host entry in Phase 1 (multiple hosts are a later phase):

| Field | Example |
|---|---|
| `ssid` | `<wifi-name>` |
| `password` | stored in NVS, never logged |
| `hermes_url` | `http://<hermes-host>:9119` |
| `api_url` | `http://<hermes-host>:8642` (optional; default port 8642 on the same host) |
| `dashboard_token` | stored in NVS |
| `api_key` | stored in NVS |
| `device_name` | optional |
| `timezone` | optional |
| `active_profile` | profile `name` chosen in the agent picker; empty until the first pick |

### 4.4 Reachability check

- Dashboard: `GET /api/status` (no auth required). Success is HTTP 200.
- API server: `GET /v1/health` (same handler as `GET /health`; no auth on that handler in
  `gateway/platforms/api_server.py` `_handle_health`). Success is HTTP 200 and JSON
  `"status": "ok"`.
- Run after Wi-Fi connects, on wake, and when the user opens Settings or the agent picker.
- Result drives the status indicator (see 6.6).
- 401/403 on an authenticated call shows "Check credentials". A transport failure shows
  "Offline".

### 4.5 Agent listing and addressing

A Hermes **agent** on the device is a Hermes **profile**. `/v1/models` does **not** list
profiles.

**List agents (dashboard):**

```http
GET /api/profiles HTTP/1.1
Host: <hermes-host>:9119
Authorization: Bearer <HERMES_DASHBOARD_SESSION_TOKEN>
```

Verified in `hermes_cli/web_routers/profiles.py` `list_profiles_endpoint` (`GET /api/profiles`)
and `_profile_to_dict`. Response:

```json
{"profiles": [{"name": "default", "display_name": "", "description": "", "is_default": true, "gateway_running": true}], "unfinished_deletes": []}
```

Pinax keeps, for each row: `name` (required), `display_name` (use `name` when empty),
`description`, `is_default`, `gateway_running`. Pinax **does not display or store** the
`path` field. Rows without a `name` are skipped. `GET /api/profiles/active` returns
`{"active": "...", "current": "..."}` and is informational only; it does not select the
device's conversation target.

**What `/v1/models` actually returns (API server):**

```http
GET /v1/models HTTP/1.1
Host: <hermes-host>:8642
Authorization: Bearer <API_SERVER_KEY>
```

`_handle_models` returns `{"object": "list", "data": [{"id": "<advertised-name>", ...}]}`.
The advertised id is the active profile name, or `"hermes-agent"` for the default profile
(`_resolve_model_name`). Under `/p/<profile>/` the primary id follows that profile. Pinax
may call this as a per-profile API-server probe after the user picks an agent. It is not
the agent list.

**Address a chosen agent (API server):**

When `gateway.multiplex_profiles` is true, secondary profiles are reached at
`/p/<profile>/...` on the shared listener (`api_server.py` module docstring;
`api_server_profile_prefix.py` `resolve_request_profile`). An unknown prefix returns HTTP
404 with `{"error": "Unknown or unconfigured profile", "code": "profile_unknown"}`.

Phase 1 URL rule (no runtime guess):

- Profile `default`: unprefixed paths, for example `POST /api/sessions`.
- Any other profile `name`: prefix every API-server path with `/p/<name>`, for example
  `POST /p/<name>/api/sessions`.
- Dashboard routes used by Pinax (`/api/profiles`, `/api/audio/transcribe`,
  `/api/plugins/kanban/...`, `/api/status`) stay unprefixed. Transcription accepts an
  optional `profile` query argument in `hermes_cli/web_routers/audio.py`; Phase 1 omits it
  and uses the dashboard's current profile for speech-to-text. The chat turn still goes to
  the chosen API-server profile.

### 4.6 Per-agent conversation session

Each profile keeps its own session id in NVS (`pinax_cfg` key `sid_<name>` truncated to the
15-character NVS key limit by hashing the profile name the same way EBOOK-SPEC.md hashes
book slugs: `sid_` plus 11 hex chars of a stable hash). Switching agents loads that
profile's session id; it does not reuse another profile's session.

Create (once per profile, or after HTTP 404 on chat):

```http
POST /api/sessions HTTP/1.1
Authorization: Bearer <API_SERVER_KEY>
Content-Type: application/json

{"title": "pinax"}
```

Success is HTTP 201 and `{"object": "hermes.session", "session": {"id": "<session_id>", ...}}`
(`_handle_create_session`, `_session_response`). Store `session.id`.

One turn:

```http
POST /api/sessions/<session_id>/chat HTTP/1.1
Authorization: Bearer <API_SERVER_KEY>
Content-Type: application/json

{"message": "<user text>"}
```

`_session_chat_user_message` accepts `message` or `input`. Pinax sends `message`. Success
body (`_handle_session_chat`):

```json
{"object": "hermes.session.chat.completion", "status": "...", "session_id": "...",
 "message": {"role": "assistant", "content": "<reply text>"}}
```

Pinax renders `message.content`. Empty content shows "No reply text". Timeout default 120 s.
On timeout the prompt stays on screen marked "no reply yet".

`POST /v1/responses` remains available on the API server; Phase 1 conversation continuity
uses the sessions API above, not a client-side transcript replay.

Non-streaming is the Phase 1 path: show "Thinking…" until the full JSON response arrives.
Streaming (`POST /api/sessions/{session_id}/chat/stream`) is deferred.

### 4.7 Voice push-to-talk pipeline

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
    P-->>U: Show transcript; OK sends, Down cancels
    P->>A: POST /api/sessions/{id}/chat {message: transcript}
    A-->>P: {message: {content: reply}}
    P-->>U: Render reply on e-ink (page with Up/Down)
```

- Transcription endpoint: `POST /api/audio/transcribe` on the dashboard backend
  (`hermes_cli/web_routers/audio.py`). Body: `{"data_url": "data:<mime>;base64,<audio>", "mime_type": "<mime>"}`.
  The data URL must be base64. `audio/wav` is in `_AUDIO_MIME_EXTENSIONS`. Response:
  `{"ok": true, "transcript": "...", "provider": "..."}`. An empty transcript means no
  speech was detected. Upload over the size limit returns 413.
- Recording limits: default max 30 s per utterance (16 kHz, 16-bit mono ≈ 960 KB), buffered
  in PSRAM. The microphone is powered only while recording.
- Confirmation is **on** in Phase 1: after transcription the screen shows the transcript;
  OK sends it as the chat `message`; Down cancels and discards the clip.
- The transcript is sent as a normal session chat turn to the **chosen** agent (§4.5, §4.6).

### 4.8 Agent picker (device)

- After Hermes is reachable, `GET /api/profiles` fills the picker.
- The picker lists `display_name` or `name`, one row per profile, Up/Down to move, OK to
  choose.
- The chosen `name` is stored as `active_profile` in NVS and shown on Home and Conversation.
- If the list is empty or the request fails, the picker shows "Offline" or "Check
  credentials" and keeps the previous choice if one exists.
- Picking a different agent switches the session id as in §4.6. It does not delete the
  previous agent's session id.

### 4.9 Quiet-home defaults

- The buzzer (Sticky: GPIO48 PWM passive buzzer) is **disabled by default**. No boot chime,
  no notification tones, no error beeps.
- All status feedback is visual: status bar icons and short text on e-ink.
- Microphone is only powered while recording, and the screen shows "Listening…" whenever
  it is on.

### 4.10 Wi-Fi status, reconnect, and unreachable Hermes

- After configuration is stored, the device joins the saved SSID as a station.
- Status values: `connecting`, `connected` (SSID and IP shown only on the device),
  `failed`, `reconnecting`.
- On Wi-Fi loss: retry with exponential backoff starting at 1 s, cap 30 s, while USB-powered
  or while the user is interacting. After the idle timeout on battery, stop retrying until
  the next button press.
- Hermes unreachable: Conversation and Kanban show "Offline". Phase 1 does **not** queue
  prompts for later replay (outbox replay is a later phase). The last reply stays on screen
  marked stale.
- Changing Wi-Fi or host is done from Settings (§6.5) or by provisioning again (§5).

---

## 5. Provisioning

Zero-cloud provisioning: no vendor app, no account, no internet.

1. First boot without stored configuration shows the setup screen. Options:
   - **USB-C serial (primary):** the host tool `tools/pinax-provision.py config` sends one
     line `PINAX_SET_CONFIG {json}` over the USB-C serial port. The device validates the
     JSON, stores it in NVS namespace `pinax_cfg`, and replies `PINAX_OK` or
     `PINAX_ERR <reason>`.
   - **Local setup access point:** the device starts an open AP named `Pinax-Setup` and
     serves a small setup page at `http://192.168.4.1` in any browser. The AP stops as
     soon as configuration is saved.
   Configuration JSON fields: `ssid` (required), `password`, `hermes_url` (required,
   `http://` or `https://`), optional `api_url`, `dashboard_token`, `api_key`,
   `device_name`, `timezone`.
   Secrets are never echoed back over serial or shown on the setup page.
   `PINAX_GET_STATUS` returns `configured`, `ssid`, and `hermes_url` only.
2. Setup collects: Wi-Fi SSID/password, Hermes dashboard URL, API server URL, dashboard
   session token, API server key, device name, time zone.
3. Credentials are stored in NVS and never displayed in full after entry.
4. Settings can replace SSID, password, `hermes_url`, `api_url`, `dashboard_token`, and
   `api_key` and then reconnect (§6.5).

---

## 6. UX & screens

Target display for layout: 800×480, 4-gray. Layouts scale to other sizes through the
Display HAL.

### 6.1 Navigation model

Phase 1 screens: **Setup**, **Wi-Fi status**, **Home**, **Agent picker**, **Conversation**,
**Kanban** (read-only), **Settings**.

- Buttons: AI/OK = primary action (select / push-to-talk hold); Up/Down = scroll or move
  selection; long-press AI (≥ 1.5 s) = back to Home.
- Reader mode is not part of Phase 1. The OK long-press does not switch to a reader.

### 6.2 Home

- Connection status, active Hermes host (URL host only), chosen agent name.
- Actions: **Talk**, **Agents**, **Kanban**, **Settings**.
- Last reply preview (first lines); OK opens Conversation.

### 6.3 Conversation

- Chosen agent name in the header.
- Reply text, paginated. Page indicator ("3/7"). Up/Down change page.
- Hold AI to talk. Status line: Listening… / Transcribing… / Thinking… / Offline /
  Check credentials.

### 6.4 Kanban Board

See [KANBAN-SPEC.md](KANBAN-SPEC.md). Phase 1 is read-only: column list and card titles.
No move, no edit, no create.

### 6.5 Settings

- Wi-Fi: status, reconnect, start `Pinax-Setup` again to change SSID/password.
- Hermes: `hermes_url`, `api_url`, reachability of dashboard and API server, auth status
  (ok / 401). Tokens are shown as set / not set, never in full.
- Agent: current `active_profile`, open the picker.
- Device: firmware version, display controller detected (SSD1677 / SSD2677).
- Sound: buzzer off by default.

### 6.6 Status indicator vocabulary (visual)

| State | Indicator |
|---|---|
| Connected, idle | filled dot |
| Listening (mic on) | filled circle + "Listening…" |
| Thinking / waiting | "Thinking…" |
| Offline | hollow dot + "Offline" |
| Auth error | "!" + "Check credentials" |

---

## 7. Requirements summary

| ID | Requirement | Phase |
|---|---|---|
| R1 | Connect to a local Hermes host over Wi-Fi LAN with session-token auth, no internet | 1 |
| R2 | List Hermes profiles and pick any one agent | 1 |
| R3 | Send a text turn to the chosen agent and display the reply, paginated | 1 |
| R4 | View Kanban board and card titles, read-only | 1 |
| R5 | Buzzer muted by default; visual status feedback | 1 |
| R6 | Support both Sticky display controllers | 1 |
| R7 | Push-to-talk voice via Hermes `/api/audio/transcribe` | 1 |
| R8 | Zero-cloud provisioning over USB-C serial JSON and the local `Pinax-Setup` AP | 1 |
| R9 | Wi-Fi status, reconnect, and Settings to change network or host | 1 |
| R10 | Move Kanban cards between columns and mark done | later |
| R11 | Create/edit Kanban cards, comments | later |
| R12 | Offline ebook reader (EBOOK-SPEC.md) | later |
| R13 | BLE HID keyboard input | later |
| R14 | Offline outbox with replay | later |
| R15 | Multiple Hermes hosts, switchable | later |
| R16 | BLE GATT phone bridge and Tailscale/Headscale roaming | later |
| R17 | Second hardware target (Linux SBC + e-ink) | later |

---

## 8. Phased build plan

### Phase 1 — MVP (Sticky)

Owner MVP, in build order:

- Host CI that builds the PlatformIO project with no hardware attached.
- Power-hold pins and a serial boot log.
- E-paper panel ID detect (SSD1677 / SSD2677) and a full-refresh test pattern.
- Button input events.
- NVS config store.
- USB-C serial provisioning and `Pinax-Setup` captive portal at `192.168.4.1`.
- Wi-Fi connect, reconnect, and status screen.
- Hermes reachability (`GET /api/status`, `GET /v1/health`).
- Agent list (`GET /api/profiles`) and picker screen.
- Text chat turn to the chosen agent (`POST /api/sessions`, `POST /api/sessions/{id}/chat`)
  with reply rendering and pagination.
- PDM capture to WAV in PSRAM.
- Transcribe upload and confirm screen.
- Voice turn end-to-end.
- Kanban board fetch and read-only list screen.
- Settings screen to change network and host.

Quiet defaults. Both panel controllers. No stock-firmware backup step.

### Later phases (deferred)

- Offline ebook reader (EBOOK-SPEC.md). Keep the spec; do not implement it in Phase 1.
- Kanban card moves, mark done, create, edit, comments.
- BLE HID keyboard.
- Persistent outbox and replay.
- Multiple Hermes hosts.
- Tailscale/Headscale and the BLE phone bridge (TAILSCALE-DESIGN.md).
- Second hardware target.
