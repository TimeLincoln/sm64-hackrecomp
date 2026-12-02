# Testing sm64-hackrecomp 0.1 (preview)

sm64-hackrecomp turns a HackerSM64 hack into a native game for your PC. You need:

- the hack's **package** (`.hackpack`), made by the hack's author with `hackpack create`
- your own **Super Mario 64 (USA)** ROM in `.z64` format

The release contains no game content. Your game is built on your computer from your ROM, for your own use: it
contains code recompiled from Super Mario 64, so **share packages, never the games you build**.

This is a preview: expect rough edges, and please report what you find (see the end).

## Linux (x86_64 or ARM64)

1. Install the build tools (one time):

   | Distribution | Command |
   |---|---|
   | Debian, Ubuntu, Mint | `sudo apt install python3 clang cmake ninja-build build-essential git pkgconf` |
   | Arch, Manjaro | `sudo pacman -S --needed python clang cmake ninja base-devel git` |
   | Fedora | `sudo dnf install python3 clang cmake ninja-build gcc gcc-c++ make git` |

   Python 3.11 or newer is needed. Games also need SDL 2.26 or newer and a Vulkan driver. The AppImages need a 2024
   or newer distribution (glibc 2.39+): Ubuntu 24.04+, Debian 13+, Fedora 40+, or a current Arch/Manjaro.

2. Download `sm64-hackrecomp-0.1.0-x86_64.AppImage` (or `-aarch64`) and make it executable:

       chmod +x sm64-hackrecomp-0.1.0-*.AppImage

3. Build the game:

       ./sm64-hackrecomp-0.1.0-x86_64.AppImage build MyHack.hackpack --vanilla "Super Mario 64 (USA).z64"

   The first build of each HackerSM64 version takes a few minutes (it builds the reference ROM once and caches it in
   `~/.cache/sm64-hackrecomp`); after that, building a game takes about a minute.

4. Run the AppImage it made, e.g. `./my-hack.AppImage`. Saves and settings are in `~/.local/share/HackRecomp/<hack>/`.

## Windows (x86_64)

Windows builds the game natively, but rebuilding the hack ROM needs Linux tools, so that step runs in WSL.

1. Install (one time):
   - **Python 3.11+** from python.org (tick "Add python.exe to PATH").
   - **Visual Studio 2022 Build Tools** with the *Desktop development with C++* workload and the *C++ Clang tools for
     Windows* component. This provides `clang-cl`, `cmake` and `ninja`.
   - **WSL** with Ubuntu (`wsl --install` in an administrator PowerShell), then inside Ubuntu the Linux tools from the
     table above.

2. Download and unzip `sm64-hackrecomp-0.1.0-windows-x86_64.zip`, and also download the Linux
   `sm64-hackrecomp-0.1.0-x86_64.AppImage` into the same folder.

3. Rebuild the hack ROM, in a WSL (Ubuntu) terminal in that folder:

       chmod +x sm64-hackrecomp-0.1.0-x86_64.AppImage
       APPIMAGE_EXTRACT_AND_RUN=1 ./sm64-hackrecomp-0.1.0-x86_64.AppImage rom MyHack.hackpack \
           --vanilla "/mnt/c/path/to/Super Mario 64 (USA).z64" -o hack.z64

4. Build the game, in an **x64 Native Tools Command Prompt for VS 2022** in the unzipped folder:

       sm64-hackrecomp-0.1.0-windows-x86_64\hackpack.cmd build MyHack.hackpack --rom hack.z64

5. Run `my-hack\my-hack.exe`. Saves and settings are in `%APPDATA%\HackRecomp\<hack>\`.

## Controls

Controllers work as an N64 pad (A/B on the bottom/left face buttons, Z on the left trigger, C buttons on the right
stick). Keyboard: WASD or arrows move, X = A, C = B, Z = Z, Enter = Start, Q/E = L/R, IJKL = C buttons, TFGH = D-pad,
F11 or Alt+Enter = fullscreen.

## What to report

Open an issue with:

- your OS and version, CPU, GPU and driver
- the hack and its version, and which step failed (or what went wrong in the game)
- the output of the failing command; build logs are in the cache folder named in the error
- for crashes or glitches in the game: what you were doing, and whether it happens every time

Also useful: whether sound, controllers and saving work, and how the game performs.
