#include "screens.h"

namespace pinax::ui {

Mode toggle_mode(Mode mode) {
    return mode == Mode::KanbanHermes ? Mode::Reader : Mode::KanbanHermes;
}

Screen default_screen(Mode mode) {
    return mode == Mode::Reader ? Screen::ReaderLibrary : Screen::HomeKanban;
}

const char* screen_name(Screen screen) {
    switch (screen) {
        case Screen::HomeKanban: return "Home/Kanban";
        case Screen::Conversation: return "Conversation";
        case Screen::VoicePtt: return "Voice PTT";
        case Screen::ReaderLibrary: return "Ebook Reader: Library";
        case Screen::ReaderPage: return "Ebook Reader";
        case Screen::SetupAp: return "Setup AP";
        case Screen::Settings: return "Settings";
    }
    return "Unknown";
}

void render(Screen, const StatusBar&) {
    // Layouts (stock-inspired: thin status bar on top, content, footer hints):
    //  Home/Kanban : status bar, column counts, selected card title, footer actions.
    //  Voice PTT   : large "Listening..." indicator while recording, transcript after.
    //  Reader      : book title + chapter header, text body, page/progress footer
    //                (EBOOK-SPEC.md §5).
    //  Setup AP    : "Join Wi-Fi Pinax-Setup, then open http://192.168.4.1".
}

}  // namespace pinax::ui
