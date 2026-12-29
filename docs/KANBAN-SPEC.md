# Pinax Hermes Kanban Specification

Status: draft specification.
The Hermes Kanban board is a **first-class** Pinax screen.

**Phase 1 (MVP) is read-only:** the device fetches the live board and shows columns and
card titles. Card moves, mark-done, create, edit, and comments are later phases
(SPEC.md §8).

**Live-only.** Kanban on Pinax is a live view of the Hermes Kanban API. There is
**no offline Kanban cache and no offline edit queue**: when the Hermes host is
unreachable, the Kanban screen shows an "Offline" notice instead of board data.
The microSD card is reserved for the later offline Ebook Reader
(see [EBOOK-SPEC.md](EBOOK-SPEC.md)).

## 1. Upstream verification

Verified against `NousResearch/hermes-agent` `main`, commit `a892beb8c6cd46b828145f73bc1285ed9da787e2` (2026-12-29), files:

- `plugins/kanban/dashboard/plugin_api.py` (backend routes)
- `plugins/kanban/dashboard/manifest.json` (plugin manifest; UI tab at `/kanban`)
- `hermes_cli/kanban_workflow.py` (columns and manual transitions)
- `hermes_cli/kanban_db.py` (`Task` data class, DB location)

The Kanban dashboard plugin is a UI plugin that is off by default in some Hermes setups;
its API routes are mounted by the dashboard/webapp backend at `/api/plugins/kanban/`.
Whether the routes are available when the UI plugin is disabled is
**TBD pending local Hermes version check**. If they are not, the fallback is the
`hermes kanban` CLI on the host, which Pinax cannot call directly; enabling the plugin is
then a host setup requirement.

Data lives under the Hermes root: the `default` board DB is `~/.hermes/kanban.db`;
additional boards keep their own DB under the boards directory. Pinax never reads the DB
directly; it only uses the HTTP API.

All routes below are relative to `http://<hermes-host>:<dashboard-port>/api/plugins/kanban`.
Most accept `?board=<slug>`; omitting it uses the active board.

## 2. Data model

### 2.1 Columns (statuses)

From `DEFAULT_WORKFLOW` in `hermes_cli/kanban_workflow.py`, left to right:

| Status | Label | Drag target in dashboard | Pinax treatment |
|---|---|---|---|
| `triage` | Triage | yes | shown |
| `todo` | Todo | yes | shown |
| `scheduled` | Scheduled | no | shown, read-mostly |
| `ready` | Ready | yes | shown |
| `running` | Running | no | shown; cannot be set directly |
| `blocked` | Blocked | yes | shown |
| `review` | Review | no | shown |
| `done` | Done | yes | shown |
| `archived` | (filter toggle, not a column) | — | hidden unless "show archived" |

`GET /workflow` returns the columns (order, label, icon, drag target) and the manual move
allow-list. Pinax should read it at startup instead of hard-coding columns, so future
per-board workflows keep working.

Manual transitions allowed by the default workflow:

| From | Allowed targets |
|---|---|
| `triage` | `todo`, `ready` |
| `todo` | `triage`, `scheduled`, `ready` |
| `scheduled` | `triage`, `todo`, `ready` |
| `ready` | `triage`, `todo`, `scheduled`, `blocked`, `review`, `done` |
| `running` | `triage`, `todo`, `scheduled`, `ready`, `blocked`, `review`, `done` |
| `blocked` | `triage`, `todo`, `scheduled`, `ready`, `done` |
| `review` | `triage`, `todo`, `ready`, `done` (upstream notes `review → todo` currently lands in `ready`) |
| `done` | `triage`, `todo`, `ready` |
| `archived` | `triage`, `todo`, `ready` (restore) |

The dashboard refuses `status: "running"` with "Cannot set status to 'running' directly;
use the dispatcher/claim path".

### 2.2 Task (card) fields

Fields of `kanban_db.Task` (serialized with `asdict`), plus fields the API adds:

| Field | Type | Notes |
|---|---|---|
| `id` | string | Task id |
| `title` | string | |
| `body` | string / null | Description |
| `assignee` | string / null | Hermes profile |
| `status` | string | One of the statuses above |
| `priority` | int | Higher sorts first in queue columns |
| `created_by` | string / null | |
| `created_at`, `started_at`, `completed_at` | int / null | Unix epoch seconds |
| `tenant` | string / null | Used as a filter |
| `project_id` | string / null | |
| `result` | string / null | |
| `workspace_kind`, `workspace_path`, `branch_name` | | Host paths; Pinax should not display paths |
| `claim_lock`, `claim_expires`, `worker_pid`, `last_heartbeat_at`, `current_run_id` | | Worker/dispatcher state |
| `consecutive_failures`, `last_failure_error`, `max_retries` | | |
| `block_kind`, `block_recurrences`, `scheduled_until` | | |
| `workflow_template_id`, `current_step_key` | | |
| `skills`, `model_override`, `provider_override`, `reasoning_effort` | | |
| `goal_mode`, `goal_max_turns`, `session_id`, `idempotency_key`, `max_runtime_seconds`, `completion_contract` | | |
| `age` | object | Added: `created_age_seconds`, `started_age_seconds`, `time_to_complete_seconds` |
| `latest_summary` | string / null | Added: latest run summary (200-char preview on `/board`, full on `/tasks/{id}`) |
| `current_run_started_at` | int / null | Added |
| `link_counts` | object | Added on `/board`: `parents`, `children` |
| `comment_count` | int | Added on `/board` |
| `progress` | object / null | Added on `/board`: `done`, `total` for children |
| `diagnostics`, `warnings` | | Added when diagnostics exist; `warnings` has `count`, `kinds`, `latest_at`, `highest_severity` |

Hermes Kanban has no separate "tags" field; Pinax treats `tenant`, `project_id`,
`assignee` and `priority` as the card's labels for display and filtering.

## 3. HTTP API

### 3.1 Endpoints Pinax uses

| Method | Path | Purpose | Phase |
|---|---|---|---|
| GET | `/board` | Full board grouped by column. Query: `tenant`, `include_archived`, `board`, `workflow_template_id`, `current_step_key`. Returns `columns: [{name, tasks[]}]`, `tenants`, `assignees`, `latest_event_id`, `now` | 1 (read-only) |
| GET | `/tasks/{task_id}` | Card detail: `task`, `comments`, `events`, `attachments`, `links` (`parents`, `children`), `link_tasks`, `child_results`, `runs` | later |
| PATCH | `/tasks/{task_id}` | Update `status`, `assignee`, `priority`, `title`, `body`, `result`, `block_reason`, `summary`, `metadata`, model/reasoning overrides. Returns `{"task": ...}` | later |
| GET | `/workflow` | Columns and manual move allow-list | later |
| GET | `/boards` | All boards with counts and the `current` slug | later |
| POST | `/tasks` | Create card. Body: `title` (required), `body`, `assignee`, `tenant`, `priority`, `parents`, `triage`, `idempotency_key`, `project_id`, others. Returns `{"task": ...}`, possibly with `warning` | 2 |
| POST | `/tasks/{task_id}/comments` | Add comment. Body: `body` (required), `author`. Returns `{"ok": true}` | 2 |
| POST | `/tasks/bulk` | Same patch for many ids; returns per-id `results` | 2 (optional) |
| GET | `/stats` | Board statistics | 2 (optional) |
| GET | `/assignees` | Known assignees | 2 |
| GET | `/projects` | Projects for filtering/scoping | 2 (optional) |
| WS | `/events` | Live event stream (docked mode). Query credential `?token=`; optional `board` and `since` cursor. Sends `{"events": [...], "cursor": ...}` | 2 (optional) |

Other upstream routes exist (attachments, links, runs, diagnostics, dispatch, board
administration, profiles, orchestration, estimates). Pinax does not need them for
Phase 1–2; board administration stays in the desktop UI.

### 3.2 Error semantics (from source)

| Code | Meaning for Pinax |
|---|---|
| 400 | Invalid input (e.g. unknown status, empty title, malformed board slug) — show message |
| 401/403 | Auth failure — show "Check credentials" |
| 404 | Unknown task, or unknown/archived board |
| 409 | Transition refused, e.g. moving to `ready`/`done`/`review` while parent dependencies are not done; the detail names the blocking parents. Show the detail text |
| 413 | Attachment too large (not used by Pinax) |

### 3.3 Example calls

```http
GET /api/plugins/kanban/board?board=default HTTP/1.1
Host: <hermes-host>:9120
Authorization: Bearer <HERMES_DASHBOARD_SESSION_TOKEN>
```

Move a card to done:

```http
PATCH /api/plugins/kanban/tasks/<task_id> HTTP/1.1
Host: <hermes-host>:9120
Authorization: Bearer <HERMES_DASHBOARD_SESSION_TOKEN>
Content-Type: application/json

{"status": "done", "summary": "Completed from Pinax"}
```

Create a card (Phase 2):

```http
POST /api/plugins/kanban/tasks HTTP/1.1
Content-Type: application/json

{"title": "Order replacement filter", "body": "From Pinax", "triage": true,
 "idempotency_key": "pinax-<device>-<uuid>"}
```

Response shapes beyond the top-level keys listed above are **TBD pending local Hermes
version check** (capture real responses from the target Hermes version during Phase 1).

## 4. E-ink Kanban UX (800×480, 4-gray)

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Kanban · default ▾        ● online   synced 13:42            [Filter] [⟳]     │
├──────────────────────────────────────────────────────────────────────────────┤
│ ‹ Triage 2 │ Todo 5 │ Ready 3 │[Running 1]│ Blocked 1 │ Review 2 │ Done 14 › │
├──────────────────────────────────────────────────────────────────────────────┤
│ ▶ P3  Fix display driver detection on SSD2677            agent-a   💬2  2/3   │
│   P1  Write Pinax Kanban cache                           —         ⚠          │
│   P0  Update README                                                          │
│   ...                                                                        │
├──────────────────────────────────────────────────────────────────────────────┤
│ [↑ Up] [↓ Down] column/card                                 1/2       │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Column navigation

- **Column tabs / carousel:** a tab strip across the top lists columns with card counts.
  Left/right swipe or touch on a tab switches column. Columns that do not fit scroll
  horizontally (‹ ›).
- Empty columns are still listed so the board structure is always visible.
- Remember the last viewed column and board per host.

### 4.2 Card list

- One row per card: priority marker (`P<n>`), title (truncated to fit), assignee,
  comment count, child progress (`done/total`), warning badge when `warnings` exists.
- Running cards show elapsed time from `current_run_started_at`.
- Sort order follows the server (queue columns: priority desc, created asc; done: newest
  completed first).
- Up/Down buttons move the selection; selection highlight uses a light gray fill (partial
  refresh of the two affected rows).

### 4.3 Card detail

Phase 1 shows the selected card title only. Full card detail is a later phase.

- Title, status, priority, assignee, labels (`tenant`, `project_id`).
- Body (scrollable), latest summary, result.
- Comments and recent events (scrollable).
- Links: parents/children with titles and statuses (from `link_tasks`).
- Actions at the bottom: **Move…**, **Done**, **Comment**, **Back** (later phases).

### 4.4 Quick actions

| Action | Implementation | Phase |
|---|---|---|
| Move column | "Move…" opens a list of allowed targets for the card's current status (from `/workflow`); `PATCH /tasks/{id}` with `status` | later |
| Mark done | Shortcut for `PATCH` `{"status": "done"}`; confirm on screen first | later |
| Add card | Voice (push-to-talk → transcript → either `POST /tasks`, or a chat prompt asking Hermes to create the card), BLE keyboard / on-screen keyboard, or on-screen presets (saved title templates) | 2 |
| Comment | Voice or keyboard → `POST /tasks/{id}/comments` | 2 |
| Filter | By column, tenant, assignee, board, project | 1 (column only), later (rest) |
| Refresh | Manual refresh; periodic poll while the Kanban screen is open and the device is on USB | 1 |

Moves that the server refuses (409) leave the card where it was and show the server's
reason (e.g. blocking parents).

### 4.5 Refresh strategy

- **Docked mode:** poll `GET /board` every 30–60 s (configurable), or use the `/events`
  WebSocket and refetch `/board` when `latest_event_id` advances. Only refresh the screen
  if the rendered content changed.
- **Battery mode:** refresh on wake and on manual refresh only; no background polling.
- Use partial refresh for row/selection changes; full refresh when switching columns or
  after the partial-refresh limit.

## 5. Conflict handling

- **Optimistic UI with confirmation:** a move is shown as "pending" (dotted outline) until
  the server responds; on success the board is refetched; on failure the pending state is
  removed and the error shown.
- **Concurrent changes:** a card may be moved by an agent between Pinax's last fetch and the
  user's action. Before applying a move, Pinax may refetch `GET /tasks/{id}`; if the status
  changed since display, show "Card changed to <status> — apply anyway?" (configurable).
- **Dependency refusals (409):** never retried automatically; show the blocking parents.
- **Idempotency:** card creation sends an `idempotency_key` so a retried request does not
  create duplicates. Status moves are naturally idempotent when the target equals the
  current status only if the server accepts it; otherwise a replay that gets 409 is treated
  as "already changed" and resolved by refetching.
- **Deleted cards (404):** remove from local view and show a brief notice.

## 6. Unreachable host (no offline cache)

- Kanban is live-only. Pinax does not store board snapshots, card details, or pending
  card changes on microSD or internal flash.
- The currently displayed board is kept in RAM only while the Kanban screen is open.
- If a fetch or a card change fails because the host is unreachable or returns an auth
  error, the Kanban screen shows "Offline" or "Check credentials" and keeps the last
  live view in RAM marked stale until the next successful fetch. No change is queued.
- A card change is applied only when the live API confirms it.

## 7. Open items

- Confirm Kanban plugin API availability when the plugin UI is disabled on the host.
- Capture real JSON responses for `/board`, `/tasks/{id}`, `/workflow`, `/boards` from the
  Hermes version used locally.
- Confirm `basic` auth header handling for non-browser clients on the dashboard backend.
- Confirm `/events` WebSocket auth for a device using the session token.
