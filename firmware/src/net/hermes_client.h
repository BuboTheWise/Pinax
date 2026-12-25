// Local Hermes HTTP client contract (SPEC.md §4, KANBAN-SPEC.md).
// Endpoints were verified against upstream hermes-agent source; payload details
// marked TBD in the specs stay TBD until checked on a running Hermes version.
#pragma once

#include <cstddef>
#include <cstdint>

namespace pinax::hermes {

// Dashboard / webapp backend (default port 9119), Authorization: Bearer <session token>.
constexpr const char* KANBAN_BOARD_PATH = "/api/plugins/kanban/board";
constexpr const char* KANBAN_TASKS_PATH = "/api/plugins/kanban/tasks";
constexpr const char* TRANSCRIBE_PATH = "/api/audio/transcribe";
// Gateway API server (default port 8642), Authorization: Bearer <API_SERVER_KEY>.
constexpr const char* RESPONSES_PATH = "/v1/responses";

struct Host {
    char dashboard_url[128];
    char api_url[128];
};

// Polls GET /api/plugins/kanban/board and updates the cached board snapshot.
bool poll_kanban_board(const Host& host);

// POST /api/audio/transcribe with a base64 WAV data URL; then POST /v1/responses.
bool transcribe_wav(const Host& host, const uint8_t* wav, size_t wav_len, char* transcript, size_t len);
bool send_prompt(const Host& host, const char* prompt, char* reply, size_t len);

}  // namespace pinax::hermes
