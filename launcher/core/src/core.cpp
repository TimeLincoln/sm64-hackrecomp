// The hackrecomp core: runs one recompiled HackerSM64 hack with N64ModernRuntime, RT64 and SDL2.
//
// A hack's game executable (built locally, see launcher/game) describes its recompiled code with a HackrecompGame and
// calls hackrecomp_run(). Players start it as
//
//   <game> [hack.z64]
//
// The ROM is the hack ROM the player rebuilt from their own vanilla ROM and the hacker's package; the recompiled
// code was generated from that same ROM, and only that ROM is accepted. Once accepted it is kept in the data folder,
// so later launches need no argument. A ROM named <save ID>.z64 beside the executable (where `hackpack build`
// puts it) is picked up on the first launch too.
#include <SDL.h>
#if defined(_WIN32) || defined(__APPLE__)
#include <SDL_syswm.h>   // not on Linux: it pulls in X11, whose `None` macro clashes with ultramodern's enums
#endif

#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <vector>

#include "librecomp/game.hpp"
#include "librecomp/rsp.hpp"
#include "ultramodern/ultramodern.hpp"
#include "ultramodern/renderer_context.hpp"
#include "ultramodern/error_handling.hpp"
#include "ultramodern/events.hpp"
#include "ultramodern/input.hpp"
#include "ultramodern/threads.hpp"

#include "hackrecomp/game.h"
#include "rt64_context.hpp"
#include "sections.hpp"

#ifdef __APPLE__
#include <SDL_metal.h>
#endif

namespace {

const HackrecompGame *game;   // set by hackrecomp_run, which every callback here runs after
std::u8string game_id;

// ---------------------------------------------------------------- window and events

SDL_Window *window;

ultramodern::gfx_callbacks_t::gfx_data_t create_gfx() {
    SDL_SetHint(SDL_HINT_GAMECONTROLLER_USE_BUTTON_LABELS, "0");   // positional face buttons on every pad
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMECONTROLLER | SDL_INIT_HAPTIC) != 0) {
        fprintf(stderr, "SDL_Init failed: %s\n", SDL_GetError());
        std::exit(EXIT_FAILURE);
    }
    return nullptr;
}

ultramodern::renderer::WindowHandle create_window(ultramodern::gfx_callbacks_t::gfx_data_t) {
    Uint32 flags = SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI;
#if defined(__APPLE__)
    flags |= SDL_WINDOW_METAL;
#elif defined(__linux__)
    flags |= SDL_WINDOW_VULKAN;
#endif
    window = SDL_CreateWindow(game->name, SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, 1280, 960, flags);
    if (!window) {
        fprintf(stderr, "SDL_CreateWindow failed: %s\n", SDL_GetError());
        std::exit(EXIT_FAILURE);
    }
#if defined(_WIN32)
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    SDL_GetWindowWMInfo(window, &info);
    return ultramodern::renderer::WindowHandle{ info.info.win.window, GetCurrentThreadId() };
#elif defined(__APPLE__)
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    SDL_GetWindowWMInfo(window, &info);
    SDL_MetalView view = SDL_Metal_CreateView(window);
    return ultramodern::renderer::WindowHandle{ info.info.cocoa.window, SDL_Metal_GetLayer(view) };
#else
    return window;
#endif
}

// ---------------------------------------------------------------- controllers

std::array<SDL_GameController *, 4> pads{};

void open_pad(int device_index) {
    if (!SDL_IsGameController(device_index)) return;
    for (auto &p : pads) {
        if (!p) { p = SDL_GameControllerOpen(device_index); return; }
    }
}

void close_pad(SDL_JoystickID id) {
    for (auto &p : pads) {
        if (p && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(p)) == id) {
            SDL_GameControllerClose(p);
            p = nullptr;
        }
    }
}

// Events must be handled on the main thread; librecomp calls this every millisecond from there.
void update_gfx(ultramodern::gfx_callbacks_t::gfx_data_t) {
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        switch (e.type) {
            case SDL_QUIT: ultramodern::quit(); break;
            case SDL_CONTROLLERDEVICEADDED: open_pad(e.cdevice.which); break;
            case SDL_CONTROLLERDEVICEREMOVED: close_pad(e.cdevice.which); break;
            case SDL_KEYDOWN:
                if (e.key.keysym.sym == SDLK_F11 || (e.key.keysym.sym == SDLK_RETURN && (e.key.keysym.mod & KMOD_ALT))) {
                    bool full = SDL_GetWindowFlags(window) & SDL_WINDOW_FULLSCREEN_DESKTOP;
                    SDL_SetWindowFullscreen(window, full ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
                }
                break;
        }
    }
}

enum : uint16_t {
    N64_A = 0x8000, N64_B = 0x4000, N64_Z = 0x2000, N64_START = 0x1000,
    N64_DU = 0x0800, N64_DD = 0x0400, N64_DL = 0x0200, N64_DR = 0x0100,
    N64_L = 0x0020, N64_R = 0x0010, N64_CU = 0x0008, N64_CD = 0x0004, N64_CL = 0x0002, N64_CR = 0x0001,
};

void poll_input() {}   // state is read directly in get_input; SDL updates it on the main thread

float axis(SDL_GameController *p, SDL_GameControllerAxis a) {
    return SDL_GameControllerGetAxis(p, a) / 32767.0f;
}

// HACKRECOMP_AUTOPLAY=1 (testing): taps A through the menus for 14 s, then runs Mario in a slow circle,
// jumping now and then. Replaces player 1's input.
bool autoplay(uint16_t *buttons, float *x, float *y) {
    static const bool on = std::getenv("HACKRECOMP_AUTOPLAY") != nullptr;
    if (!on) return false;
    static const Uint64 start = SDL_GetTicks64();
    const double t = (SDL_GetTicks64() - start) / 1000.0;
    *buttons = 0; *x = 0; *y = 0;
    if (t < 14) {
        if (std::fmod(t, 1.0) < 0.1) *buttons = N64_A;
    } else {
        *x = (float)std::sin(t * 0.7); *y = (float)std::cos(t * 0.7);
        if (std::fmod(t, 1.3) < 0.15) *buttons = N64_A;
        if (std::fmod(t, 7.0) < 0.1) *buttons |= N64_B;
    }
    return true;
}

bool get_input(int controller, uint16_t *buttons, float *x, float *y) {
    if (controller == 0 && autoplay(buttons, x, y)) return true;
    SDL_GameController *p = pads[controller];
    uint16_t b = 0;
    float sx = 0, sy = 0;

    if (p) {
        static const std::pair<SDL_GameControllerButton, uint16_t> map[] = {
            { SDL_CONTROLLER_BUTTON_A, N64_A }, { SDL_CONTROLLER_BUTTON_X, N64_B },
            { SDL_CONTROLLER_BUTTON_B, N64_B }, { SDL_CONTROLLER_BUTTON_START, N64_START },
            { SDL_CONTROLLER_BUTTON_LEFTSHOULDER, N64_L }, { SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, N64_R },
            { SDL_CONTROLLER_BUTTON_DPAD_UP, N64_DU }, { SDL_CONTROLLER_BUTTON_DPAD_DOWN, N64_DD },
            { SDL_CONTROLLER_BUTTON_DPAD_LEFT, N64_DL }, { SDL_CONTROLLER_BUTTON_DPAD_RIGHT, N64_DR },
        };
        for (auto [sdl, n64] : map) if (SDL_GameControllerGetButton(p, sdl)) b |= n64;
        if (axis(p, SDL_CONTROLLER_AXIS_TRIGGERLEFT) > 0.3f) b |= N64_Z;
        if (axis(p, SDL_CONTROLLER_AXIS_TRIGGERRIGHT) > 0.3f) b |= N64_R;
        const float cx = axis(p, SDL_CONTROLLER_AXIS_RIGHTX), cy = axis(p, SDL_CONTROLLER_AXIS_RIGHTY);
        if (cx < -0.5f) b |= N64_CL;
        if (cx > 0.5f) b |= N64_CR;
        if (cy < -0.5f) b |= N64_CU;
        if (cy > 0.5f) b |= N64_CD;
        sx = axis(p, SDL_CONTROLLER_AXIS_LEFTX);
        sy = -axis(p, SDL_CONTROLLER_AXIS_LEFTY);
    }

    if (controller == 0) {   // keyboard always drives player 1
        const Uint8 *k = SDL_GetKeyboardState(nullptr);
        static const std::pair<SDL_Scancode, uint16_t> keys[] = {
            { SDL_SCANCODE_X, N64_A }, { SDL_SCANCODE_C, N64_B }, { SDL_SCANCODE_Z, N64_Z },
            { SDL_SCANCODE_RETURN, N64_START }, { SDL_SCANCODE_Q, N64_L }, { SDL_SCANCODE_E, N64_R },
            { SDL_SCANCODE_I, N64_CU }, { SDL_SCANCODE_K, N64_CD }, { SDL_SCANCODE_J, N64_CL }, { SDL_SCANCODE_L, N64_CR },
            { SDL_SCANCODE_T, N64_DU }, { SDL_SCANCODE_G, N64_DD }, { SDL_SCANCODE_F, N64_DL }, { SDL_SCANCODE_H, N64_DR },
        };
        for (auto [sc, n64] : keys) if (k[sc]) b |= n64;
        float kx = (k[SDL_SCANCODE_D] || k[SDL_SCANCODE_RIGHT]) - (k[SDL_SCANCODE_A] || k[SDL_SCANCODE_LEFT]);
        float ky = (k[SDL_SCANCODE_W] || k[SDL_SCANCODE_UP]) - (k[SDL_SCANCODE_S] || k[SDL_SCANCODE_DOWN]);
        if (kx || ky) {
            const float len = std::sqrt(kx * kx + ky * ky);
            sx = kx / len; sy = ky / len;
        }
    } else if (!p) {
        return false;
    }

    *buttons = b; *x = sx; *y = sy;
    return true;
}

void set_rumble(int controller, bool on) {
    if (pads[controller]) SDL_GameControllerRumble(pads[controller], on ? 0xC000 : 0, on ? 0xC000 : 0, on ? 1000 : 0);
}

ultramodern::input::connected_device_info_t get_connected_device_info(int controller) {
    using namespace ultramodern::input;
    if (controller == 0 || pads[controller]) return { Device::Controller, Pak::None };
    return { Device::None, Pak::None };
}

// ---------------------------------------------------------------- audio

SDL_AudioDeviceID audio_device;
constexpr int audio_channels = 2;

void set_frequency(uint32_t freq) {
    if (audio_device) SDL_CloseAudioDevice(audio_device);
    SDL_AudioSpec want{}, have{};
    want.freq = (int)freq;
    want.format = AUDIO_S16SYS;
    want.channels = audio_channels;
    want.samples = 512;
    audio_device = SDL_OpenAudioDevice(nullptr, 0, &want, &have, 0);
    if (!audio_device) { fprintf(stderr, "SDL_OpenAudioDevice failed: %s\n", SDL_GetError()); return; }
    SDL_PauseAudioDevice(audio_device, 0);
}

// Samples arrive in guest memory order: each 32-bit word holds an L/R pair with its halves swapped.
void queue_samples(int16_t *samples, size_t count) {
    if (!audio_device) return;
    static std::vector<int16_t> buf;
    buf.resize(count);
    for (size_t i = 0; i + 1 < count; i += 2) { buf[i] = samples[i + 1]; buf[i + 1] = samples[i]; }
    SDL_QueueAudio(audio_device, buf.data(), (Uint32)(count * sizeof(int16_t)));
}

size_t get_frames_remaining() {
    if (!audio_device) return 0;
    return SDL_GetQueuedAudioSize(audio_device) / (sizeof(int16_t) * audio_channels);
}

// ---------------------------------------------------------------- RSP, errors

RspUcodeFunc *get_rsp_microcode(const OSTask *task) {
    return task->t.type == M_AUDTASK ? game->audio_ucode : nullptr;   // graphics tasks go to RT64
}

void message_box(const char *msg) {
    fprintf(stderr, "%s\n", msg);
    SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, game->name, msg, window);
}

// Save format: the hacker raises the package's save_format in a release that can't load older saves. When it differs
// from the format recorded on the last run, the existing saves folder is moved aside (never deleted) and the player
// is told where it went. Data folders from before this existed count as format 1.
void check_save_format(const std::filesystem::path &dir) {
    namespace fs = std::filesystem;
    const fs::path marker = dir / "save_format.txt", saves = dir / "saves";
    long previous = 1;
    if (std::ifstream in{ marker }; in) in >> previous;

    std::error_code ec;
    const bool have_saves = fs::is_directory(saves, ec) && !fs::is_empty(saves, ec);
    const long format = game->save_format;
    const std::string name = game->name;
    if (previous != format && have_saves) {
        char date[16];
        const std::time_t now = std::time(nullptr);
        std::strftime(date, sizeof date, "%Y-%m-%d", std::localtime(&now));
        fs::path moved = dir / ("saves (format " + std::to_string(previous) + ", moved " + date + ")");
        for (int n = 2; fs::exists(moved, ec); n++)
            moved = dir / ("saves (format " + std::to_string(previous) + ", moved " + date + ") " + std::to_string(n));
        fs::rename(saves, moved, ec);
        if (ec) {
            const std::string msg = "This version of " + name + " can't use saves from earlier versions, "
                                    "and they could not be moved aside (" + ec.message() + "). Move this folder away "
                                    "yourself to start fresh:\n\n" + saves.string();
            message_box(msg.c_str());
            std::exit(EXIT_FAILURE);
        }
        const std::string msg = "This version of " + name + " can't use saves from earlier versions, so "
                                "it starts with new save files. Your old saves were kept here:\n\n" + moved.string();
        fprintf(stderr, "%s\n", msg.c_str());
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_INFORMATION, game->name, msg.c_str(), nullptr);
    }
    if (previous != format || !fs::exists(marker, ec)) {
        std::ofstream out{ marker };
        out << format << "\n";
    }
}

std::string rom_error(recomp::RomValidationError e) {
    using E = recomp::RomValidationError;
    switch (e) {
        case E::FailedToOpen: return "The ROM file could not be opened.";
        case E::NotARom: return "This file is not an N64 ROM.";
        case E::IncorrectVersion:
            return "This is a different build of " + std::string(game->name) + " than the one this program was made for. "
                   "Rebuild the ROM from your vanilla ROM and the hack's package.";
        default:
            return "This is not the ROM this program was made for. It needs the hack ROM rebuilt from your vanilla "
                   "ROM and the hack's package (not the vanilla ROM itself).";
    }
}

} // namespace

extern "C" HACKRECOMP_CORE_API int hackrecomp_run(int argc, char **argv, const HackrecompGame *g) {
    game = g;
    SDL_SetMainReady();   // SDL is used without SDL_main (the game executable has a plain main)
    if (game->abi != HACKRECOMP_GAME_ABI) {
        const std::string msg = "This game was built for a different version of the hackrecomp core library (interface "
                                + std::to_string(game->abi) + ", this library has " + std::to_string(HACKRECOMP_GAME_ABI)
                                + "). Rebuild the game against this core.";
        fprintf(stderr, "%s\n", msg.c_str());
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "hackrecomp", msg.c_str(), nullptr);
        return EXIT_FAILURE;
    }
    game_id = std::u8string(reinterpret_cast<const char8_t *>(game->save_id));

    char *pref = SDL_GetPrefPath("HackRecomp", game->save_id);
    const std::filesystem::path config_dir = pref ? std::filesystem::path(pref) : std::filesystem::current_path();
    SDL_free(pref);
    recomp::register_config_path(config_dir);

    hackrecomp_register_sections(*game);

    // The game is identified by the ROM it was recompiled from (the game executable computes this at build time).
    recomp::GameEntry entry{};
    entry.rom_hash = game->rom_xxh3;
    entry.internal_name = game->rom_internal_name;
    entry.display_name = game->name;
    entry.game_id = game_id;
    entry.save_type = recomp::SaveType::AllowAll;
    entry.is_enabled = true;
    entry.entrypoint_address = game->entrypoint_address;
    entry.entrypoint = game->entrypoint;
    entry.on_init_callback = hackrecomp_register_fixed_sections;
    recomp::register_game(entry);

    // A ROM given on the command line is checked against that identity and, if it matches, kept in the data
    // folder; later launches can then omit it. librecomp accepts .z64, .n64 and .v64 byte orders.
    if (argc >= 2 && argv[1][0] != '-') {
        const recomp::RomValidationError result = recomp::select_rom(argv[1], game_id);
        if (result != recomp::RomValidationError::Good) {
            const std::string msg = std::string(argv[1]) + "\n\n" + rom_error(result);
            message_box(msg.c_str());
            return EXIT_FAILURE;
        }
    } else {
        recomp::check_all_stored_roms();
        bool found = recomp::is_rom_valid(game_id);
        if (!found) {
            if (char *base = SDL_GetBasePath()) {
                const std::filesystem::path beside = std::filesystem::path(base) / (std::string(game->save_id) + ".z64");
                SDL_free(base);
                std::error_code ec;
                if (std::filesystem::exists(beside, ec))
                    found = recomp::select_rom(beside, game_id) == recomp::RomValidationError::Good;
            }
        }
        if (!found) {
            fprintf(stderr, "usage: %s <hack.z64>\n", argv[0]);
            message_box("Start this program with the hack ROM (built from your vanilla ROM and the hack's package) "
                        "the first time. After that it remembers it.");
            return EXIT_FAILURE;
        }
    }
    check_save_format(config_dir);
    recomp::start_game(game_id, "");

    recomp::Configuration cfg{};
    cfg.argc = argc;
    cfg.argv = argv;
    cfg.project_version.major = 0;
    cfg.project_version.minor = 1;
    cfg.project_version.patch = 0;
    cfg.rsp_callbacks.get_rsp_microcode = get_rsp_microcode;
    cfg.renderer_callbacks.create_render_context = hackrecomp_create_render_context;
    cfg.audio_callbacks.queue_samples = queue_samples;
    cfg.audio_callbacks.get_frames_remaining = get_frames_remaining;
    cfg.audio_callbacks.set_frequency = set_frequency;
    cfg.input_callbacks.poll_input = poll_input;
    cfg.input_callbacks.get_input = get_input;
    cfg.input_callbacks.set_rumble = set_rumble;
    cfg.input_callbacks.get_connected_device_info = get_connected_device_info;
    cfg.gfx_callbacks.create_gfx = create_gfx;
    cfg.gfx_callbacks.create_window = create_window;
    cfg.gfx_callbacks.update_gfx = update_gfx;
    cfg.error_handling_callbacks.message_box = message_box;
    recomp::start(cfg);   // returns on quit, after the renderer has stopped and saves are flushed

    // Exit without tearing anything down. Game threads are not stopped on quit, and the one running at that moment
    // may still be finishing a frame (touching guest memory, queueing audio); closing SDL or audio under it would
    // crash. The OS reclaims everything at process exit.
    fflush(stdout);
    fflush(stderr);
    std::_Exit(EXIT_SUCCESS);
}
