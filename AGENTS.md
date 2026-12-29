# AGENTS.md — Pinax repository conventions

Pinax is a local-first physical companion firmware and protocol for interacting with
Hermes agents. This file defines the conventions for everyone (human or autonomous agent)
working in this repository.

## Repository layout (planned)

```text
core/                 Pinax Core: protocol client, session/offline queue, caches,
                      screen/UX state machines, HAL interfaces. Must not include
                      target-specific headers or pin numbers.
targets/
  sticky/             Reference Target #1: Seeed Studio reTerminal Sticky (ESP32-S3).
  <other-target>/     Future targets (e.g. Linux SBC + e-ink HAT).
protocol/             Protocol schemas: Hermes client messages, BLE bridge GATT
                      definitions, test vectors.
tools/                Host-side tools: simulators, provisioning, test harnesses.
docs/                 Specifications (current contents).
```

Current scaffold: `firmware/` holds the PlatformIO/ESP-IDF project (HAL interfaces in
`firmware/include/pinax_hal.h`, Sticky target in `firmware/src/hal/`), `tools/` holds
`pinax-provision.py`, and `tests/` holds its pytest suite.

## Hardware-abstraction boundaries

- `core/` depends only on the HAL interfaces it declares (Display, Input, Audio-In,
  Transport, Power, Storage, Clock). It never references GPIO numbers, panel controller
  registers, or vendor SDKs.
- `targets/<name>/` implements the HAL interfaces for one device and owns its pin map,
  drivers, board bring-up and power sequencing.
- Display controller differences (e.g. Sticky SSD1677 vs SSD2677) are handled inside the
  target's display driver and hidden behind the Display HAL.
- Protocol code (Hermes HTTP/WS client, BLE bridge framing) lives in `core/` and is
  transport-agnostic; transports implement the Transport HAL.

## Design invariants

1. **Local-first.** No feature may require a cloud service, vendor portal account, or
   internet access. Remote access goes over the user's own LAN, VPN or tailnet.
2. **No chat-platform dependencies.** Do not add Telegram or Discord integrations.
3. **Quiet by default.** Audible output (buzzer/tones) is disabled unless the user opts in.
   Default feedback is visual.
4. **Secrets stay on the device.** Wi-Fi credentials, Hermes tokens and keys are stored in
   device storage (e.g. NVS) and never logged, committed, or sent anywhere except to the
   configured Hermes host.
5. **Graceful offline.** Every network feature must define behavior when the Hermes host is
   unreachable.

## OPSEC rules (public repository)

Never commit, in any file, commit message, issue, or pull request:

- personal names or personal usernames;
- real home paths (write `/home/<user>` instead);
- private hostnames or device names from a home network;
- LAN or tailnet IP addresses (use placeholders such as `<hermes-host>`,
  `hermes.example.lan`, or `<tailnet-name>`);
- personal email addresses (the repository identity is `BuboTheWise <bubo.the.wise@gmail.com>`);
- credentials, tokens, Wi-Fi passwords, or keys of any kind.

Before pushing, scan the diff for the items above.

## Commit identity

- Author and committer: `BuboTheWise <bubo.the.wise@gmail.com>`.
- Commit messages: short imperative summary, optional body explaining why.

## Development conventions

- Read the relevant spec in `docs/` before changing behavior; update the spec in the same
  change when behavior or protocol details change.
- Mark any Hermes API detail that has not been verified against upstream source or a running
  Hermes version as `TBD pending local Hermes version check`. Do not invent endpoints.
  Phase 1 agent listing is `GET /api/profiles` on the dashboard backend; `/v1/models` is
  not a profile list (SPEC.md §4.5).
- Keep changes small and self-contained; one logical change per commit.
- Core logic (protocol parsing, screen layout, queues) should be testable on the host
  without hardware; add host-side unit tests where practical.
- Target builds must keep working for every supported hardware revision of that target
  (for the Sticky: both SSD1677 and SSD2677 panels).
- Work proceeds autonomously from the specs and issues; no approval step is required before
  implementing, committing, or pushing completed work.
