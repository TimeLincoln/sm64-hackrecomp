# Third-party notices

sm64-hackrecomp is licensed under the GNU General Public License v3.0 (see `LICENSE`). It builds on the projects
below. All of their licenses are compatible with GPL-3.0; anyone distributing the core library must ship it under
GPL-3.0 with its source (including the patches in `patches/`) and keep the notices of the components it contains.

## What the GPL covers

This is a description of how the project is built, not legal advice.

- **The core library** (`libhackrecomp_core`: N64ModernRuntime, RT64, SDL2 and this project's code) is the only
  binary that is distributed. It is GPL-3.0; its source is this repository plus the third-party projects listed
  below, with the patches in `patches/`. It contains no game or hack code.
- **A hack's package** (made with `hackpack create`) is a patch against a public HackerSM64 build plus metadata.
  It contains no code from this project or the projects below, and nothing in it is linked with them.
- **A hack's game executable** is generated and compiled on the player's own machine from their own ROM, and is
  never distributed. The GPL places conditions on distributing a program, not on building or running it for
  yourself, so hackers are not asked to publish their hack's source under GPL-3.0 or any other license.

## Code in this repository derived from other projects

| Path | Derived from | License |
|---|---|---|
| `patches/N64Recomp/*` | [N64Recomp](https://github.com/N64Recomp/N64Recomp) | MIT |
| `hackpack/n64recomp_names.py` (function name lists) | N64Recomp `src/symbol_lists.cpp` | MIT |
| `patches/N64ModernRuntime/*` | [N64ModernRuntime](https://github.com/N64Recomp/N64ModernRuntime) | GPL-3.0 |

N64Recomp's license, for the material above:

```
The MIT License (MIT)

Copyright (c) 2024 Wiseguy

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

## Linked into the core library (not included in this repository)

| Component | License |
|---|---|
| [N64ModernRuntime](https://github.com/N64Recomp/N64ModernRuntime) (librecomp, ultramodern) | GPL-3.0 |
| &nbsp;&nbsp;miniz, o1heap, nlohmann/json, sse2neon | MIT |
| &nbsp;&nbsp;xxHash | BSD-2-Clause |
| &nbsp;&nbsp;moodycamel concurrentqueue | Simplified BSD (or Boost) |
| [RT64](https://github.com/rt64/rt64) | MIT |
| &nbsp;&nbsp;plume, re-spirv, ddspp, hlslpp, imgui, implot, im3d, stb, D3D12MemoryAllocator, VulkanMemoryAllocator, volk | MIT |
| &nbsp;&nbsp;zstd | BSD-3-Clause (dual-licensed with GPL-2.0; used under BSD) |
| &nbsp;&nbsp;nativefiledialog-extended | zlib |
| &nbsp;&nbsp;Vulkan-Headers, metal-cpp (macOS) | Apache-2.0 |
| &nbsp;&nbsp;mupen64plus-core API headers (include path only) | GPL-2.0-or-later |
| [SDL2](https://github.com/libsdl-org/SDL) | zlib |
| N64Recomp-generated code headers (`recomp.h`) | MIT |

Used only at build time and not part of the launcher: N64Recomp and RSPRecomp (MIT), RT64's shader tools
(DXC, SPIRV-Cross). RT64's Project64 plugin headers are not used by this build.

## Not distributed

HackerSM64 and its tools are fetched and built on the player's or hacker's machine from the public repository at
pinned release commits; this repository contains none of their code. No game content (ROMs, code or assets derived
from them) is part of this repository, the packages it creates, or the launcher's source.
