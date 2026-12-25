// Minimalist stock-inspired e-paper screens (800x480).
#pragma once

#include <cstdint>

namespace pinax::ui {

enum class Screen : uint8_t {
    HomeKanban,   // Kanban / Hermes mode: board glance and quick actions
    Conversation,
    VoicePtt,     // push-to-talk: "Listening..." while the AI button is held
    ReaderLibrary,
    ReaderPage,
    SetupAp,      // "Join Pinax-Setup, open 192.168.4.1"
    Settings,
};

enum class Mode : uint8_t { KanbanHermes, Reader };

struct StatusBar {
    bool wifi_connected;
    bool offline;
    int battery_percent;
    const char* clock;  // "HH:MM" from RTC, may be null
};

// Long-press threshold for OK to switch modes (EBOOK-SPEC.md §6).
constexpr uint32_t MODE_SWITCH_LONG_PRESS_MS = 1500;

Mode toggle_mode(Mode mode);
Screen default_screen(Mode mode);
const char* screen_name(Screen screen);

// Rendering entry points. Each draws into the core framebuffer; the target
// pushes it through the Display HAL. Scaffold: no drawing yet.
void render(Screen screen, const StatusBar& status);

}  // namespace pinax::ui
