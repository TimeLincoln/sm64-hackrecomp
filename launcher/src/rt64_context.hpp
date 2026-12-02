#pragma once
#include <cstdint>
#include <memory>
#include "ultramodern/renderer_context.hpp"

std::unique_ptr<ultramodern::renderer::RendererContext> hackrecomp_create_render_context(
    uint8_t *rdram, ultramodern::renderer::WindowHandle window, bool developer_mode);
