# sm64-hackrecomp

Toolchain for shipping HackerSM64 ROM hacks as native PC games, without sharing the hack's source or any
Nintendo content. Players supply only their own Super Mario 64 (USA) ROM.

Status: **preview (0.1)**. Binary releases for Linux x86_64 and ARM64 (AppImage) and Windows x86_64 (zip); tested
in play on Linux x86_64. Windows on ARM and macOS are not supported yet.

## Players

Download a release and see [TESTING.md](TESTING.md). In short:

    sm64-hackrecomp-0.1.0-x86_64.AppImage build MyHack.hackpack --vanilla "Super Mario 64 (USA).z64"

builds the game on your computer from your own ROM: on Linux an AppImage, on Windows a folder (`hackpack.cmd build`,
with the ROM step in WSL). `hackpack rom` only rebuilds the hack ROM. Games are for your own use; share packages,
never the games you build.

## Packager (`python -m hackpack`)
The hacker's package is a diff against a *reference build* — public HackerSM64 at a pinned commit, built
reproducibly (pinned GCC) from the player's own vanilla ROM — so it carries only the hacker's changes.

    export HACKPACK_MIPS_GCC12=/path/to/mips-linux-gnu-gcc-12/bin
    python -m hackpack create --profile hackersm64-2.3.0 --vanilla sm64.us.z64 \
        --hack mygame.z64 --elf sm64.elf --name "My Hack" -o mygame.hackpack
    python -m hackpack verify mygame.hackpack --vanilla sm64.us.z64

A package (format 2) holds:
- `patch.bps`: Flips delta between the *expanded* reference and hack ROMs (every Yay0 block decompressed),
  so an edit inside a compressed segment ships only the changed bytes, never a re-encoded copy of the segment.
- `layout.json`: the hack ROM's block layout; the player side recompresses each block with the reference
  build's own `slienc` and checks it against the recorded hash.
- `functions.txt`: function boundaries for the recompiler (from the ELF, or HackerSM64's embedded map).
- `hackpack.json`: profile, hashes, leak-scan result.

`create` scans every shipped byte against the decompressed reference: runs of 24+ bytes that match base
content are reported (a deliberately leaky linear patch scores ~8 MB; the basic test hack scores 0).

Profiles live in `profiles/`. `testhacks/basic` builds a test hack (config flags, physics tweak, new
object, level edit, dialog, texture recolor) from v2.3.0.

Nothing game-derived is committed: ROMs, patches, packages and caches are git-ignored.

## Supported HackerSM64 releases (format 3)

Each release has a profile in `profiles/`. Pass `--build-dir <hack>/build/us_n64` to `create` so every
compressed segment can be expanded, whatever compression the hack uses: the packager pairs each `X.szp` with its
`X.bin` and identifies the codec by re-encoding with the release's own tool. Without `--build-dir`, only Yay0
blocks are found, by scanning the ROM.

| Profile | Default compression | Status |
|---|---|---|
| hackersm64-2.0.9, 2.1.0–2.1.3, 2.2.0 | rnc1 | tested: create + verify byte-exact |
| hackersm64-2.3.0 | yay0 | tested |
| hackersm64-2.4.0 | lz4t | tested |
| hackersm64-2.0.0–2.0.3 | rnc1 | unsupported: level link fails with GCC 12 (needs an older toolchain) |

Only published releases are supported; unreleased master is not. `flips` is a single pinned build (from v2.3.0's
FlipsSrc) shared by all profiles. Older tool sources are built with `-std=gnu17` for C and armips with `gnu++11`,
the setting HackerSM64 itself adopted in v2.3.0.

## Console / emulator target

HackerSM64 hacks can behave differently on console and on each emulator (emulator detection). The hacker picks what
the PC version reports when packaging; players can't change it.

- GUI: `python -m hackpack gui`. Set "Runs as" to Console, or to Emulator and pick one from the Emulator dropdown.
- CLI: `create ... --target console` (default), or `--target emulator --emulator <profile>`.
- `python -m hackpack emulators --profile <release> --hack-source <your source tree>` lists the choices for a hack.

With the hack's source folder (the GUI fills it in from the build folder), the choices are narrowed to what the
source can tell apart: every `EMU_*` / `SUPPORTS_*` name and `gIsConsole` the code mentions (comments and the
detection code itself excluded) counts as a check, valued from the hack's own `emutest.h`, and emulators no check
distinguishes are merged into one choice. Emulators that behave like console are left out; pick Console. Checks in
disabled `#ifdef` code still count, so this can list an extra choice but never hides a real difference. Without a
source folder, every profile is listed.

Profiles live in `profiles/emulators.toml`: parallel_launcher, simple64, ares, mupen64plus, project64_4,
project64_3, project64_1_2, cen64. Each lists the result HackerSM64's detection gives on that emulator, per release
family. At recompile time `detect_emulator()` is replaced by a hook that writes that result, so none of the probes
run. v2.0.9 has no per-emulator detection and only tells console from emulator. Not offered: Wii VC (its EEPROM
blobs can't run in the port) and libpl (Parallel Launcher reports no libpl support).

## Launcher: the core and the game executable

A playable game is two parts:

- **The core** (`launcher/core`, `libhackrecomp_core`): N64ModernRuntime, RT64, SDL2 and this project's runtime, as
  one shared library. It contains no game or hack code and is the only binary that is ever distributed. It is
  GPL-3.0, with its source here.
- **The game executable** (`launcher/game`): the code N64Recomp and RSPRecomp generate from the hack ROM, plus a
  small `main` that describes the game to the core. It is built on the player's machine from their own ROM and is
  never distributed.

Fetch the third-party runtime (pinned commits, with this project's patches applied; see `third_party.toml`):

    python tools/fetch_third_party.py          # into .cache/third_party

Build and install the core once:

    cmake -S launcher/core -B core-build -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
        -DHACKRECOMP_THIRD_PARTY=.cache/third_party -DCMAKE_INSTALL_PREFIX=<core dir>
    cmake --build core-build && cmake --install core-build --component hackrecomp_core

`hackpack build` does the rest automatically. By hand, build a hack's game against it (a few seconds; only the
generated code is compiled):

    cmake -S launcher/game -B game-build -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
        -DCMAKE_PREFIX_PATH=<core dir> -DHACKRECOMP_GAME_DIR=<recompiled output> -DHACKRECOMP_ROM=<hack.z64> \
        -DHACKRECOMP_GAME_ID=<save_id> -DHACKRECOMP_SAVE_FORMAT=<save_format> -DHACKRECOMP_GAME_NAME="<name>"
    cmake --build game-build

`launcher/core/include/hackrecomp/game.h` is the interface between the two; `HACKRECOMP_GAME_ABI` changes when it
does, and the core refuses games built against another version. When a hack ships its own copy of a C library
routine (`memcpy`, `sprintf`, ...), the game uses it; the core's versions are fallbacks.

N64Recomp, N64ModernRuntime and RT64 publish no versioned releases, so `third_party.toml` pins each to the commit
this project is tested with. The patches in `patches/` are maintained here as part of this project; each one's
header says why it exists and when it can be dropped. To move to a newer upstream, change the pin, fetch into a fresh
directory, and fix or drop any patch the script reports as no longer applying.

## Releases

`.github/workflows/release.yml` builds the releases on GitHub Actions and, for a `v*` tag, publishes them as a
pre-release. Linux releases are AppImages that also carry the MIPS GCC for reference builds (`tools/build_mips_gcc.sh`)
and appimagetool; `tools/package_release.py` assembles them. CI links a hand-written stand-in game
(`launcher/game/tests/smoke`) against each core; releases contain no game content.

## Contributors

- [TimeLincoln](https://github.com/TimeLincoln): project lead
- Claude (Anthropic): co-developer, via [Claude Code](https://claude.com/claude-code); credited as co-author on
  each commit

## License

GPL-3.0 (see `LICENSE`). The launcher links N64ModernRuntime, which is GPL-3.0; every other component is under a
GPL-3.0-compatible license. Details and the notices to keep when distributing builds: `THIRD_PARTY_NOTICES.md`.
