First preview of sm64-hackrecomp: build native PC games from HackerSM64 hack packages and your own Super Mario 64
(USA) ROM. **For testing and feedback.** See [TESTING.md](https://github.com/TimeLincoln/sm64-hackrecomp/blob/main/TESTING.md) for how to use it and what to report.

| Download | For |
|---|---|
| `sm64-hackrecomp-*-x86_64.AppImage` | Linux on x86_64 (and the ROM step in WSL on Windows) |
| `sm64-hackrecomp-*-aarch64.AppImage` | Linux on ARM64 |
| `sm64-hackrecomp-*-windows-x86_64.zip` | Windows on x86_64 |

These downloads contain no game content: each game is built on your computer from your own ROM. Share hack packages,
never the games you build.

Known limits of this preview:
- Tested in play on Linux x86_64 only; Linux ARM64 and Windows builds are compiled and link-tested in CI.
- On Windows, rebuilding the hack ROM runs in WSL.
- Building games needs a C compiler and CMake on your system (see TESTING.md).
- Windows on ARM and macOS are not supported yet.

Licensed under GPL-3.0; source and third-party notices are in the repository.
