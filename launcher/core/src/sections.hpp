#pragma once
#include <cstdint>
#include "recomp.h"

struct HackrecompGame;
void hackrecomp_register_sections(const HackrecompGame &game);
void hackrecomp_register_fixed_sections(uint8_t *rdram, recomp_context *ctx);
