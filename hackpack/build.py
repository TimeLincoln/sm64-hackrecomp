"""Player side: turn a hack package plus the player's own vanilla ROM into a playable game.

  hackpack rom   PACKAGE --vanilla ROM -o HACK.z64        rebuild the hack ROM (needs the reference build: Unix tools)
  hackpack build PACKAGE (--vanilla ROM | --rom HACK.z64) [-o DIR] [--folder]

`build` rebuilds the hack ROM (or takes one `rom` made, e.g. in WSL on Windows), recompiles it with N64Recomp and
RSPRecomp and compiles the result against the hackrecomp core. On Linux the game is one AppImage, DIR/<save ID>.AppImage;
elsewhere (or with --folder) it is a folder, DIR/<save ID>/, holding the executable, the core's runtime libraries and
the hack ROM. Everything is generated on this machine from the player's own ROM, for this machine only.
"""
import json, os, pathlib, platform, shutil, subprocess, sys, tempfile, tomllib, zipfile, zlib, struct
from . import refbuild, recomp, rsp, rom as romlib
from .expand import collapse, expand, Codecs, blocks_from_build

ROOT = refbuild.ROOT
FORMAT = 3
EXE = '.exe' if os.name == 'nt' else ''


def open_package(path):
    z = zipfile.ZipFile(path)
    meta = json.loads(z.read('hackpack.json'))
    if meta.get('format') != FORMAT:
        sys.exit(f"package format {meta.get('format')} is not supported by this version (expects {FORMAT})")
    return z, meta


def rebuild_rom(z, meta, vanilla, source=None):
    """The hack ROM, rebuilt from the reference build of the player's vanilla ROM and the package's patch."""
    prof = refbuild.load_profile(meta['profile'])
    ref_path = refbuild.build_reference(prof, vanilla, source=source)
    ref = ref_path.read_bytes()
    if romlib.sha1(ref) != meta['reference_sha1']:
        sys.exit('the reference build differs from the one the package was made against '
                 '(is this a Super Mario 64 (USA) ROM?)')
    codecs = Codecs(refbuild.tools_dir(prof))
    ref_x, _ = expand(ref, blocks_from_build(refbuild.build_dir(prof), ref, codecs)[0], codecs)
    with tempfile.TemporaryDirectory() as td:
        pp, rx, hx = (pathlib.Path(td) / n for n in ('p.bps', 'ref.x', 'hack.x'))
        pp.write_bytes(z.read('patch.bps')); rx.write_bytes(ref_x)
        subprocess.run([str(refbuild.flips(prof, source=source)), '--apply', str(pp), str(rx), str(hx)],
                       capture_output=True)
        rom = collapse(hx.read_bytes(), json.loads(z.read('layout.json')), codecs) if hx.exists() else None
    if rom is None or romlib.sha1(rom) != meta['hack_sha1']:
        sys.exit('could not rebuild the hack ROM exactly from this package')
    return rom


# ---------------------------------------------------------------- tools

def _first(*paths):
    return next((p for p in paths if p and p.exists()), None)


def core_prefix():
    """The installed hackrecomp core: HACKRECOMP_CORE, the release folder itself, or a development install."""
    env = os.environ.get('HACKRECOMP_CORE')
    for p in (pathlib.Path(env) if env else None, ROOT, ROOT / '.cache' / 'core'):
        if p and (p / 'lib' / 'cmake' / 'hackrecomp_core').exists(): return p
    sys.exit('hackrecomp core not found: run this from a release folder, or set HACKRECOMP_CORE to a core install')


def recompiler(name):
    env = os.environ.get('HACKRECOMP_TOOLS')
    p = _first(*(d / (name + EXE) for d in (pathlib.Path(env) if env else None, ROOT / 'bin',
                                            ROOT / '.cache' / 'third_party' / 'N64Recomp' / 'build') if d))
    if not p: sys.exit(f'{name} not found: run this from a release folder, or set HACKRECOMP_TOOLS')
    return p


def host_tools():
    missing = [t for t in ('cmake', 'ninja') if not shutil.which(t)]
    cc = ('clang-cl', 'clang-cl') if os.name == 'nt' else ('clang', 'clang++')
    if not shutil.which(cc[0]): missing.append(cc[0])
    if missing: sys.exit('needed to compile the game, not found on PATH: ' + ', '.join(missing))
    return cc


def run(cmd, cwd, what):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        log = pathlib.Path(cwd) / (what.replace(' ', '_') + '.log')
        log.write_text(r.stdout + r.stderr)
        sys.exit(f'{what} failed (log: {log})\n' + '\n'.join((r.stdout + r.stderr).splitlines()[-15:]))
    return r


# ---------------------------------------------------------------- steps

def sections_from_package(z):
    if 'recomp/hack.syms.toml' not in z.namelist():
        sys.exit('this package has no recompiler symbols: the hacker must create it with --elf')
    text = z.read('recomp/hack.syms.toml').decode()
    secs = [{'name': s['name'], 'rom': s['rom'], 'vram': s['vram'], 'size': s['size'],
             'functions': [(f['vram'], f['size'], f['name']) for f in s['functions']]}
            for s in tomllib.loads(text)['section']]
    return secs, text


def recompile(z, meta, rom, work):
    """N64Recomp + RSPRecomp output in work/RecompiledFuncs and work/rsp."""
    secs, syms_text = sections_from_package(z)
    prof = refbuild.load_profile(meta['profile'])
    data = {k: int(v, 16) for k, v in meta.get('recomp_data', {}).items()}
    for d in ('RecompiledFuncs', 'rsp'):
        shutil.rmtree(work / d, ignore_errors=True); (work / d).mkdir(parents=True)
    (work / 'hack.syms.toml').write_text(syms_text)
    cfg, info = recomp.config(rom, secs, romlib.header(rom)['entry'], target=meta.get('target', 'console'),
                              family=prof.get('emutest_family', '2.1'), data=data, rom_name='hack.z64')
    (work / 'recomp.toml').write_text(cfg)
    print(f"recompiling: {sum(len(c['functions']) for c in secs)} functions, {info['trap_patches']} trap and "
          f"{info['dpc_patches']} DPC patches, {len(info['spin_hooks'])} spin-loop hooks")
    run([recompiler('N64Recomp'), 'recomp.toml'], work, 'N64Recomp')
    recomp.write_externs(work / 'RecompiledFuncs')
    syms = {k: int(v, 16) for k, v in meta.get('rsp_symbols', {}).items()}
    try:
        (work / 'rsp' / 'aspMain.toml').write_text(rsp.config(rom, '../hack.z64', secs, syms))
    except ValueError as e:
        sys.exit(str(e))
    run([recompiler('RSPRecomp'), 'aspMain.toml'], work / 'rsp', 'RSPRecomp')


def compile_game(meta, work, prefix):
    cc, cxx = host_tools()
    core = core_prefix()
    build = work / 'build'
    print('compiling the game')
    run(['cmake', '-S', ROOT / 'launcher' / 'game', '-B', build, '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
         f'-DCMAKE_C_COMPILER={cc}', f'-DCMAKE_CXX_COMPILER={cxx}', f'-DCMAKE_PREFIX_PATH={core}',
         f'-DHACKRECOMP_GAME_DIR={work}', f'-DHACKRECOMP_ROM={work / "hack.z64"}',
         f'-DHACKRECOMP_GAME_ID={meta["save_id"]}', f'-DHACKRECOMP_GAME_NAME={meta["name"]}',
         f'-DHACKRECOMP_SAVE_FORMAT={meta.get("save_format", 1)}', f'-DCMAKE_INSTALL_PREFIX={prefix}'],
        work, 'configure')
    run(['cmake', '--build', build], work, 'compile')
    run(['cmake', '--install', build], work, 'install')


# ---------------------------------------------------------------- AppImage (Linux)

def _png(size=256):
    """The games' icon: a plain rounded tile (no artwork from any game)."""
    rows = []
    r = size // 6
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            dx, dy = max(r - x, x - (size - 1 - r), 0), max(r - y, y - (size - 1 - r), 0)
            inside = dx * dx + dy * dy <= r * r
            ring = inside and abs(x - size / 2) + abs(y - size / 2) < size * 0.28
            row += bytes((250, 250, 250, 255) if ring else (200, 40, 40, 255) if inside else (0, 0, 0, 0))
        rows.append(bytes(row))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(rows), 9)) + chunk(b'IEND', b''))


def appimagetool():
    """appimagetool and the AppImage runtime: bundled in a release (appimage/), or HACKRECOMP_APPIMAGETOOL / PATH."""
    arch = platform.machine()
    bundled = ROOT / 'appimage'
    env = os.environ.get('HACKRECOMP_APPIMAGETOOL')
    tool = _first(pathlib.Path(env) if env else None, bundled / 'appimagetool' / 'AppRun')
    tool = tool or (pathlib.Path(shutil.which('appimagetool')) if shutil.which('appimagetool') else None)
    if not tool: sys.exit('appimagetool not found (bundled in releases; or set HACKRECOMP_APPIMAGETOOL, or use --folder)')
    runtime = _first(bundled / f'runtime-{arch}')
    return tool, runtime


def normalize_modes(root):
    """AppImages are run by other users than the one who built them: folders and executables 0755, other files 0644."""
    for p in [root, *root.rglob('*')]:
        if p.is_symlink(): continue
        p.chmod(0o755 if p.is_dir() or p.stat().st_mode & 0o100 else 0o644)


def make_appimage(meta, appdir, out_file):
    sid = meta['save_id']
    (appdir / 'AppRun').write_text('#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n'
                                   f'exec "$HERE/usr/bin/{sid}" "$@"\n')
    (appdir / 'AppRun').chmod(0o755)
    (appdir / f'{sid}.desktop').write_text(
        f'[Desktop Entry]\nType=Application\nName={meta["name"]}\nExec={sid}\nIcon={sid}\nCategories=Game;\n'
        'Comment=Built locally by sm64-hackrecomp from your own ROM\nTerminal=false\n')
    (appdir / f'{sid}.png').write_bytes(_png())
    normalize_modes(appdir)
    tool, runtime = appimagetool()
    cmd = [tool, '--no-appstream', *(['--runtime-file', runtime] if runtime else []), appdir, out_file]
    env = dict(os.environ, ARCH=platform.machine(), APPIMAGE_EXTRACT_AND_RUN='1')
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env)
    if r.returncode or not out_file.exists():
        sys.exit('appimagetool failed:\n' + '\n'.join((r.stdout + r.stderr).splitlines()[-15:]))


def store_rom(meta, rom):
    """Put the ROM where the game keeps it (SDL's data folder, as librecomp does), so the first launch needs nothing."""
    if os.name == 'nt' or sys.platform == 'darwin': return None
    base = pathlib.Path(os.environ.get('XDG_DATA_HOME') or pathlib.Path.home() / '.local' / 'share')
    d = base / 'HackRecomp' / meta['save_id']
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{meta['save_id']}.z64").write_bytes(rom)
    return d


def cmd_rom(a):
    z, meta = open_package(a.package)
    rom = rebuild_rom(z, meta, a.vanilla, a.source)
    pathlib.Path(a.output).write_bytes(rom)
    print(f"hack ROM: {a.output}  ({meta['name']})")


def cmd_build(a):
    z, meta = open_package(a.package)
    if a.rom:
        rom = pathlib.Path(a.rom).read_bytes()
        if romlib.sha1(rom) != meta['hack_sha1']:
            sys.exit(f"{a.rom} is not the ROM this package builds (run `hackpack rom` with this package)")
    else:
        rom = rebuild_rom(z, meta, a.vanilla, a.source)
    sid = meta['save_id']
    work = refbuild.CACHE / 'games' / sid
    work.mkdir(parents=True, exist_ok=True)
    (work / 'hack.z64').write_bytes(rom)
    recompile(z, meta, rom, work)
    dest = pathlib.Path(a.output or '.').resolve()
    dest.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith('linux') and not a.folder:
        appdir = work / 'AppDir'
        shutil.rmtree(appdir, ignore_errors=True)
        compile_game(meta, work, appdir / 'usr' / 'bin')
        out = dest / f'{sid}.AppImage'
        make_appimage(meta, appdir, out)
        stored = store_rom(meta, rom)
        print(f"game: {out}  ({meta['name']})")
        if stored: print(f"its ROM is stored in {stored}")
    else:
        out = dest / sid
        compile_game(meta, work, out)
        (out / f'{sid}.z64').write_bytes(rom)
        print(f"game: {out / (sid + EXE)}  ({meta['name']})")
    print('This game was built from your own ROM for your own use: it contains code recompiled from Super Mario 64. '
          'Share the hack\'s package, never the game.')
