#!/usr/bin/env python3
"""Assemble a binary release: the core library, the recompilers, the packager and (on Linux) the MIPS toolchain and
appimagetool, as one AppImage on Linux or a zip on Windows. Releases contain no game content.

    python tools/package_release.py --version 0.1.0 --core <core install> --recompilers <dir with N64Recomp, RSPRecomp>
        [--toolchain <mips-gcc12 prefix>] [--appimagetool <extracted appimagetool dir> --runtime <runtime file>]
        -o <dist dir>

Layout of the release root (the AppImage's usr/share/sm64-hackrecomp, or the zip's top folder):
    bin/ lib/ include/ share/   the installed core (bin/ also holds the recompilers)
    hackpack/ profiles/         the packager
    launcher/game/              the CMake project `hackpack build` compiles games with
    toolchain/mips-gcc12/       Linux: the MIPS GCC for reference ROM builds
    appimage/                   Linux: appimagetool and the AppImage runtime, for game AppImages
"""
import argparse, os, pathlib, platform, shutil, stat, subprocess, sys, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXE = '.exe' if os.name == 'nt' else ''
DOCS = ['README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'TESTING.md', 'third_party.toml']
IGNORE = shutil.ignore_patterns('__pycache__', '*.pyc', 'tests')


def assemble(a, root):
    shutil.copytree(a.core, root, dirs_exist_ok=True)
    for t in ('N64Recomp', 'RSPRecomp'):
        shutil.copy2(pathlib.Path(a.recompilers) / (t + EXE), root / 'bin' / (t + EXE))
    shutil.copytree(ROOT / 'hackpack', root / 'hackpack', ignore=IGNORE)
    shutil.copytree(ROOT / 'profiles', root / 'profiles', ignore=IGNORE)
    shutil.copytree(ROOT / 'launcher' / 'game', root / 'launcher' / 'game', ignore=IGNORE)
    for d in DOCS: shutil.copy2(ROOT / d, root / d)
    (root / 'VERSION').write_text(a.version + '\n')
    if a.toolchain: shutil.copytree(a.toolchain, root / 'toolchain' / 'mips-gcc12', symlinks=True)
    if a.appimagetool:
        shutil.copytree(a.appimagetool, root / 'appimage' / 'appimagetool', symlinks=True)
        shutil.copy2(a.runtime, root / 'appimage' / f'runtime-{platform.machine()}')
    if os.name == 'nt':
        (root / 'hackpack.cmd').write_text('@echo off\r\nset "PYTHONPATH=%~dp0"\r\npython -m hackpack %*\r\n')


def appimage(a, out_dir):
    sys.path.insert(0, str(ROOT))
    from hackpack.build import _png, normalize_modes
    arch = platform.machine()
    appdir = out_dir / 'AppDir'
    shutil.rmtree(appdir, ignore_errors=True)
    root = appdir / 'usr' / 'share' / 'sm64-hackrecomp'
    assemble(a, root)
    run = appdir / 'AppRun'
    run.write_text('''#!/bin/sh
# sm64-hackrecomp: build playable games from HackerSM64 hack packages and your own Super Mario 64 ROM.
HERE="$(dirname "$(readlink -f "$0")")"
R="$HERE/usr/share/sm64-hackrecomp"
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    echo "sm64-hackrecomp needs Python 3.11 or newer (python3)" >&2; exit 1
fi
[ $# -eq 0 ] && set -- --help
PYTHONPATH="$R" exec python3 -m hackpack "$@"
''')
    run.chmod(run.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    (appdir / 'sm64-hackrecomp.desktop').write_text(
        '[Desktop Entry]\nType=Application\nName=sm64-hackrecomp\nExec=sm64-hackrecomp\nIcon=sm64-hackrecomp\n'
        'Categories=Development;\nTerminal=true\n')
    (appdir / 'sm64-hackrecomp.png').write_bytes(_png())
    normalize_modes(appdir)
    out = out_dir / f'sm64-hackrecomp-{a.version}-{arch}.AppImage'
    tool = pathlib.Path(a.appimagetool) / 'AppRun'
    env = dict(os.environ, ARCH=arch)
    subprocess.run([str(tool), '--no-appstream', '--runtime-file', str(a.runtime), str(appdir), str(out)],
                   check=True, env=env)
    shutil.rmtree(appdir)
    return out


def zip_release(a, out_dir):
    arch = {'AMD64': 'x86_64', 'ARM64': 'arm64'}.get(platform.machine(), platform.machine())
    name = f'sm64-hackrecomp-{a.version}-windows-{arch}'
    root = out_dir / name
    shutil.rmtree(root, ignore_errors=True)
    assemble(a, root)
    out = out_dir / f'{name}.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob('*')):
            if f.is_file(): z.write(f, f.relative_to(out_dir))
    shutil.rmtree(root)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--version', required=True)
    ap.add_argument('--core', required=True, type=pathlib.Path)
    ap.add_argument('--recompilers', required=True, type=pathlib.Path)
    ap.add_argument('--toolchain', type=pathlib.Path)
    ap.add_argument('--appimagetool', type=pathlib.Path)
    ap.add_argument('--runtime', type=pathlib.Path)
    ap.add_argument('-o', '--output', required=True, type=pathlib.Path)
    a = ap.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    if os.name == 'nt':
        out = zip_release(a, a.output)
    else:
        if not (a.toolchain and a.appimagetool and a.runtime):
            sys.exit('Linux releases need --toolchain, --appimagetool and --runtime')
        out = appimage(a, a.output)
    print(f'release: {out} ({out.stat().st_size // (1024 * 1024)} MB)')


if __name__ == '__main__':
    main()
