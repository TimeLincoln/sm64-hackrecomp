// ultramodern's renderer interface, implemented with RT64. RT64 runs the graphics microcode in HLE and presents
// through D3D12 / Vulkan (Windows), Metal (macOS) or Vulkan (Linux).
#include "hle/rt64_application.h"

#include "ultramodern/renderer_context.hpp"
#include "ultramodern/ultramodern.hpp"
#include "rt64_context.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {

uint8_t dmem[0x1000];
uint8_t imem[0x1000];
uint8_t rom_header[0x40];
uint32_t mi_intr, dpc_start, dpc_end, dpc_current, dpc_status, dpc_clock, dpc_bufbusy, dpc_pipebusy, dpc_tmem;

void check_interrupts() {}   // the runtime raises DP/VI events itself

// HACKRECOMP_TRACE=1: print renderer activity once a second (frames presented, display lists, VI state)
const bool trace = std::getenv("HACKRECOMP_TRACE") != nullptr;
uint32_t traced_dls, traced_screens;

ultramodern::renderer::GraphicsApi to_ultramodern(RT64::UserConfiguration::GraphicsAPI api) {
    using A = RT64::UserConfiguration::GraphicsAPI;
    switch (api) {
        case A::D3D12:  return ultramodern::renderer::GraphicsApi::D3D12;
        case A::Vulkan: return ultramodern::renderer::GraphicsApi::Vulkan;
        case A::Metal:  return ultramodern::renderer::GraphicsApi::Metal;
        default:        return ultramodern::renderer::GraphicsApi::Auto;
    }
}

ultramodern::renderer::SetupResult to_ultramodern(RT64::Application::SetupResult r) {
    using R = RT64::Application::SetupResult;
    using U = ultramodern::renderer::SetupResult;
    switch (r) {
        case R::Success:                  return U::Success;
        case R::DynamicLibrariesNotFound: return U::DynamicLibrariesNotFound;
        case R::InvalidGraphicsAPI:       return U::InvalidGraphicsAPI;
        case R::GraphicsAPINotFound:      return U::GraphicsAPINotFound;
        default:                          return U::GraphicsDeviceNotFound;
    }
}

class RT64Context final : public ultramodern::renderer::RendererContext {
public:
    RT64Context(uint8_t *rdram, ultramodern::renderer::WindowHandle window) {
        RT64::Application::Core core{};
#if defined(_WIN32)
        core.window = window.window;
        const uint32_t thread_id = window.thread_id;
#elif defined(__APPLE__)
        core.window.window = window.window;
        core.window.view = window.view;
        const uint32_t thread_id = 0;
#else
        core.window = window;
        const uint32_t thread_id = 0;
#endif
        core.HEADER = rom_header;
        core.RDRAM = rdram;
        core.DMEM = dmem;
        core.IMEM = imem;
        core.MI_INTR_REG = &mi_intr;
        core.DPC_START_REG = &dpc_start;
        core.DPC_END_REG = &dpc_end;
        core.DPC_CURRENT_REG = &dpc_current;
        core.DPC_STATUS_REG = &dpc_status;
        core.DPC_CLOCK_REG = &dpc_clock;
        core.DPC_BUFBUSY_REG = &dpc_bufbusy;
        core.DPC_PIPEBUSY_REG = &dpc_pipebusy;
        core.DPC_TMEM_REG = &dpc_tmem;

        ultramodern::renderer::ViRegs *vi = ultramodern::renderer::get_vi_regs();
        core.VI_STATUS_REG = &vi->VI_STATUS_REG;
        core.VI_ORIGIN_REG = &vi->VI_ORIGIN_REG;
        core.VI_WIDTH_REG = &vi->VI_WIDTH_REG;
        core.VI_INTR_REG = &vi->VI_INTR_REG;
        core.VI_V_CURRENT_LINE_REG = &vi->VI_V_CURRENT_LINE_REG;
        core.VI_TIMING_REG = &vi->VI_TIMING_REG;
        core.VI_V_SYNC_REG = &vi->VI_V_SYNC_REG;
        core.VI_H_SYNC_REG = &vi->VI_H_SYNC_REG;
        core.VI_LEAP_REG = &vi->VI_LEAP_REG;
        core.VI_H_START_REG = &vi->VI_H_START_REG;
        core.VI_V_START_REG = &vi->VI_V_START_REG;
        core.VI_V_BURST_REG = &vi->VI_V_BURST_REG;
        core.VI_X_SCALE_REG = &vi->VI_X_SCALE_REG;
        core.VI_Y_SCALE_REG = &vi->VI_Y_SCALE_REG;
        core.checkInterrupts = check_interrupts;

        RT64::ApplicationConfiguration app_config;
        app_config.appId = "hackrecomp";
        app_config.useConfigurationFile = true;   // players can tune RT64 through its own rt64.json
        app = std::make_unique<RT64::Application>(core, app_config);

        const RT64::Application::SetupResult result = app->setup(thread_id);
        setup_result = to_ultramodern(result);
        if (result != RT64::Application::SetupResult::Success) {
            app.reset();
            return;
        }
        chosen_api = to_ultramodern(app->chosenGraphicsAPI);
    }

    ~RT64Context() override { shutdown(); }

    bool valid() override { return app != nullptr; }

    bool update_config(const ultramodern::renderer::GraphicsConfig &, const ultramodern::renderer::GraphicsConfig &) override {
        return false;   // settings come from RT64's own configuration for now
    }

    void enable_instant_present() override {}

    void send_dl(const OSTask *task) override {
        traced_dls++;
        app->state->rsp->reset();
        app->interpreter->loadUCodeGBI(task->t.ucode & 0x3FFFFFF, task->t.ucode_data & 0x3FFFFFF, true);
        app->processDisplayLists(app->core.RDRAM, task->t.data_ptr & 0x3FFFFFF, 0, true);
    }

    void send_dummy_workload(uint32_t) override {}

    void update_screen() override {
        app->updateScreen();
        if (trace && ++traced_screens % 60 == 0) {
            const ultramodern::renderer::ViRegs *vi = ultramodern::renderer::get_vi_regs();
            fprintf(stderr, "[trace] screens %u, display lists %u, VI origin 0x%06X width %u status 0x%X\n",
                    traced_screens, traced_dls, vi->VI_ORIGIN_REG, vi->VI_WIDTH_REG, vi->VI_STATUS_REG);
        }
    }

    void shutdown() override {
        if (app) {
            app->end();
            app.reset();
        }
    }

    uint32_t get_display_framerate() const override { return app ? app->appWindow->getRefreshRate() : 60; }

    float get_resolution_scale() const override { return 1.0f; }

private:
    std::unique_ptr<RT64::Application> app;
};

} // namespace

std::unique_ptr<ultramodern::renderer::RendererContext> hackrecomp_create_render_context(
        uint8_t *rdram, ultramodern::renderer::WindowHandle window, bool) {
    return std::make_unique<RT64Context>(rdram, window);
}
