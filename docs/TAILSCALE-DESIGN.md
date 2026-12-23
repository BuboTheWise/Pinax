# Pinax Tailscale / Headscale Connectivity Design

Status: draft design analysis.
Goal: let a Pinax device reach its Hermes host not only on the home Wi-Fi LAN, but also
over the user's own Tailscale or self-hosted Headscale tailnet, including away from home,
while keeping the design local-first (no vendor cloud account required beyond the tailnet
the user already runs).

Kanban is in scope for every tier: the same Hermes dashboard backend serves
`/api/plugins/kanban/...` regardless of the network path, so once the device can reach the
host, viewing and managing the board works unchanged.

## 1. Hardware reality on the ESP32-S3 (reTerminal Sticky)

- The official Tailscale client (`tailscaled`) and the embeddable Go library `tsnet` are
  Go programs for general-purpose operating systems. They do not run on a bare-metal
  microcontroller such as the ESP32-S3.
- The Sticky's ESP32-S3R8 has 8 MB PSRAM and roughly 512 KB internal SRAM, shared with the
  Wi-Fi/BLE stacks, TLS, the display buffers and audio buffers. Memory is tight but not the
  only constraint.
- `esp_wireguard` gives an ESP32 a **WireGuard** tunnel, which is the data-plane protocol
  Tailscale uses, but plain WireGuard is not Tailscale. It lacks:
  - the Tailscale/Headscale control plane (node registration, network map, peer updates);
  - node/disco key rotation and key expiry handling;
  - MagicDNS name resolution;
  - DERP relay fallback and NAT traversal coordination;
  - tailnet ACLs as enforced by the coordination server's peer configuration.
  It connects to one statically configured WireGuard peer with static keys.
- **Community MCU Tailscale clients exist.** Third-party projects implement a Tailscale
  node on ESP32-class chips without Go, for example `microlink` (C), a pure-Rust ESP32-S3
  client (`tailscale-mpe-rust`), and an ESPHome external component built on microlink that
  reports Tailscale and Headscale support. These are young, unofficial projects. Pinax does
  not depend on them for Phase 1–2, but they are worth evaluating as a later native option
  (see Tier 3c). This corrects a simpler assumption that native Tailscale on an ESP32-S3 is
  impossible: the official Go stack cannot run there, but unofficial reimplementations can.

## 2. Tier overview

| Tier | Approach | Device changes | Works away from home | Recommended for |
|---|---|---|---|---|
| 1 | Tailscale/Headscale **subnet router** (home) or **travel router** on the tailnet | None (plain Wi-Fi) | Yes, via a travel router | LAN today; travel with a pocket router |
| 2 | **Phone BLE 5.0 GATT bridge** | Pinax BLE bridge client; companion bridge app on phone | Yes | True roaming with the Sticky |
| 3a | Experimental static-peer **WireGuard** (`esp_wireguard`) to a user-controlled gateway | WireGuard client on device | Yes, if the gateway is reachable | Experiment only |
| 3b | **Native Tailscale/Headscale on Linux-class targets** | New target (e.g. Raspberry Pi Zero 2 W + e-ink HAT) | Yes | Future hardware |
| 3c | Experimental **native MCU Tailscale client** (community C/Rust) | Integrate third-party stack | Yes | Research |

```mermaid
flowchart LR
    subgraph T1["Tier 1: subnet / travel router"]
        P1["Pinax (Wi-Fi)"] --> R1["Router on tailnet<br/>subnet route"] --> H1["Hermes host"]
    end
    subgraph T2["Tier 2: phone bridge"]
        P2["Pinax"] -- "BLE 5.0 GATT" --> PH["Phone bridge app<br/>Tailscale/Headscale"] -- "tailnet" --> H2["Hermes host"]
    end
    subgraph T3["Tier 3: experimental / future"]
        P3a["Pinax + esp_wireguard"] -- "static WG" --> GW["User WG gateway"] --> H3["Hermes host"]
        P3b["Linux Pinax target + tailscaled"] -- "tailnet" --> H3
    end
```

## 3. Tier 1 — Subnet router or travel router (recommended for LAN / travel router today)

**How it works**

- A machine on the home network that already runs Tailscale/Headscale advertises the home
  LAN subnet (`--advertise-routes=<lan-subnet>`). Tailnet devices can then reach LAN hosts,
  including the Hermes host, through that subnet router.
- Alternatively, the Hermes host itself is on the tailnet, and a **travel router** (a small
  pocket router running Tailscale, or any router that can route into the tailnet) provides
  a Wi-Fi network whose clients are routed to the tailnet. Pinax joins that Wi-Fi like any
  other network.

**Pinax impact**

- None on the firmware beyond configuration: the Hermes host entry may use a LAN address, a
  tailnet IP, or a MagicDNS name resolved by the router/DNS on that network. Whether the
  ESP32 resolver can resolve MagicDNS names directly depends on the DNS server handed out
  by DHCP; otherwise configure the host by IP. **TBD during implementation.**
- Zero ESP32 crypto overhead; full tailnet reachability over plain Wi-Fi.

**Requirements on the Hermes host**

- Dashboard backend bound to an interface reachable from the LAN/subnet route (not only
  loopback), with a local auth provider (`session-token` or `basic`).
- API server reachable the same way (**bind default TBD pending local Hermes version check**).

**Limits**

- Away from home, the user must carry a travel router, or the remote Wi-Fi must itself have
  a route into the tailnet.
- Hotel/captive-portal Wi-Fi may block router uplinks.

## 4. Tier 2 — Phone BLE 5.0 GATT bridge (recommended for true roaming on ESP32-S3)

**Idea:** the phone is already a tailnet node. Pinax connects to a small bridge app on the
phone over **BLE 5.0 GATT**. The bridge forwards Pinax's HTTP requests over the phone's
Tailscale/Headscale connection to the Hermes host and returns responses. No Classic
Bluetooth, A2DP or HFP is needed; BLE GATT is sufficient.

```mermaid
sequenceDiagram
    participant P as Pinax (GATT peripheral)
    participant B as Phone bridge (GATT central)
    participant H as Hermes host (tailnet)
    P->>B: Request frame: {id, method, service, path, headers, body chunks}
    B->>H: HTTP request to http://<hermes-tailnet-host>:<port><path>
    H-->>B: HTTP response (possibly streamed)
    B-->>P: Response frames: {id, status, headers} + body chunks + end
```

Roles: Pinax advertises as a GATT **peripheral** so the phone can discover and reconnect to
it; the bridge app is the **central**. (The reverse is possible but less convenient for
background reconnection on phones.)

### 4.1 GATT service design

128-bit UUIDs are placeholders to be generated for the project before implementation
(base `xxxxxxxx-504e-4158-0001-50494e415800`, "PINAX").

| Attribute | UUID (placeholder) | Properties | Purpose |
|---|---|---|---|
| Pinax Bridge Service | `00000001-504e-4158-0001-50494e415800` | primary service | Container |
| Device Info | `00000002-...` | Read | Protocol version, firmware version, device name, capabilities (JSON) |
| Control | `00000003-...` | Write, Notify | Session control: hello, auth challenge/response, keepalive, errors, flow-control window updates |
| Request TX | `00000004-...` | Notify | Pinax → bridge: framed HTTP/WS requests |
| Response RX | `00000005-...` | Write Without Response | Bridge → Pinax: framed responses and stream chunks |
| Audio TX | `00000006-...` | Notify | Pinax → bridge: voice clip frames (PCM/WAV or Opus) |
| Status | `00000007-...` | Read, Notify | Bridge state: phone tailnet up/down, Hermes reachable, queue depth |

Standard services also exposed: Device Information Service (`0x180A`), Battery Service
(`0x180F`).

Security:

- LE Secure Connections bonding with passkey entry (passkey shown on the e-ink screen).
- Only bonded phones may use the bridge characteristics (encrypted, authenticated link).
- Optional application-layer HMAC on Control frames using a shared secret provisioned at
  pairing.
- The bridge app holds the Hermes credentials or forwards the device's
  `Authorization` header unchanged; credentials are never logged.

### 4.2 Frame format

BLE ATT payload is small (MTU typically 23–517 bytes). All messages are split into frames:

| Field | Size | Description |
|---|---|---|
| `ver` | 1 byte | Protocol version (1) |
| `type` | 1 byte | `0x01` request, `0x02` response head, `0x03` body chunk, `0x04` end, `0x05` error, `0x06` ws open/frame/close, `0x10` audio start, `0x11` audio chunk, `0x12` audio end |
| `flags` | 1 byte | bit0 first, bit1 last, bit2 compressed (reserved) |
| `id` | 2 bytes | Request id (multiplexing) |
| `seq` | 2 bytes | Chunk sequence within the message |
| `len` | 2 bytes | Payload length |
| payload | `len` | Bytes |

Request head payload (JSON, UTF-8):

```json
{"method": "GET", "service": "dashboard", "path": "/api/plugins/kanban/board?board=default",
 "headers": {"Accept": "application/json"}, "host": "home-hermes"}
```

- `service` selects `dashboard` or `api` on the named Hermes host; the bridge maps it to
  host and port from its own configuration, so Pinax does not need to know tailnet addresses.
- The bridge adds authentication from its stored credentials unless the request already
  carries an `Authorization` header from the device (configurable).
- Response head: `{"status": 200, "headers": {"Content-Type": "application/json"}}`,
  followed by body chunks and `end`.

Flow control: the receiver advertises a credit window over Control; senders stop when
credits are exhausted. BLE link-layer retransmission provides reliability.

### 4.3 Voice over the bridge

- Default: send the WAV/PCM clip over Audio TX after recording (30 s at 16 kHz 16-bit ≈
  960 KB; at BLE throughput of tens of KB/s this can take tens of seconds).
- Optional: Opus encoding on the ESP32-S3 (e.g. 16 kbps → ~60 KB for 30 s) to cut transfer
  time; the bridge or Hermes host decodes to WAV before `/api/audio/transcribe`. Where
  decoding happens (bridge app vs host) is a Phase 3 design decision.
- The bridge then performs the same transcription + chat flow as the LAN path.

### 4.4 Bridge app requirements

- Runs on a phone connected to the tailnet; forwards only to configured Hermes hosts
  (allow-list), never to arbitrary URLs.
- Works in the background within mobile OS limits; reconnects to the bonded Pinax.
- Shows bridge status; no cloud backend.

### 4.5 Transport abstraction

Pinax Core sends Hermes requests through the Transport HAL. The BLE bridge implements the
same request/response interface as Wi-Fi HTTP, so chat, voice and Kanban code is identical
across tiers. Transport selection: Wi-Fi LAN if the Hermes host is reachable there,
otherwise BLE bridge if connected (configurable priority).

## 5. Tier 3 — Experimental and future targets

### 5.1 Tier 3a — Static-peer WireGuard (`esp_wireguard`)

- Pinax opens a WireGuard tunnel to a single user-controlled WireGuard gateway that can
  reach the Hermes host (the gateway may itself be on the tailnet).
- Limitations: static keys and endpoint; no Headscale/Tailscale control plane, no key
  rotation, no MagicDNS, no DERP relay. If the gateway is behind NAT without a reachable
  endpoint, it will not connect. Key compromise requires manual re-provisioning.
- Useful only as an experiment or for a fixed gateway with a public endpoint/port forward.

### 5.2 Tier 3b — Native Tailscale/Headscale on Linux-class Pinax targets

- A Linux SBC target (e.g. Raspberry Pi Zero 2 W, Luckfox-class boards, or other embedded
  Linux) with an e-ink display/HAT can run the official `tailscale` client and join
  Tailscale or a self-hosted Headscale tailnet natively, with MagicDNS and key management.
- Pinax Core and the Hermes protocol stay the same; only the target's HAL and OS networking
  differ. This is the cleanest "native tailnet device" path.

### 5.3 Tier 3c — Native MCU Tailscale client (research)

- Evaluate community ESP32 Tailscale implementations (C `microlink`, Rust ESP32-S3 client,
  ESPHome component) for: Headscale compatibility, memory footprint alongside the display,
  audio and Wi-Fi workloads, license compatibility with MIT, maintenance activity, and
  security review.
- Adopt only if evaluation shows stability; otherwise Tier 2 remains the roaming path for
  the Sticky.

## 6. Verdict

- **At home:** Tier 1. Plain Wi-Fi LAN, or a subnet router if the Hermes host is only on the
  tailnet. No firmware work beyond host configuration.
- **Roaming with the Sticky:** Tier 2 phone BLE bridge is the recommended design; it needs
  no VPN stack on the microcontroller and reuses the phone's tailnet connection.
- **Travel without a phone bridge:** Tier 1 travel router.
- **Future:** Tier 3b Linux target with native Tailscale/Headscale; Tier 3a and 3c remain
  experimental.
