"""hackpack CLI.

  python -m hackpack reference --profile ID --vanilla ROM
  python -m hackpack create    --profile ID --vanilla ROM --hack HACK.z64 [--elf sm64.elf] --name NAME -o OUT.hackpack
  python -m hackpack verify    OUT.hackpack --vanilla ROM

Players:
  python -m hackpack build     GAME.hackpack --vanilla ROM [-o DIR]     package + vanilla ROM -> playable game
  python -m hackpack rom       GAME.hackpack --vanilla ROM -o HACK.z64  only rebuild the hack ROM
  python -m hackpack build     GAME.hackpack --rom HACK.z64 [-o DIR]    build from a ROM `rom` made (e.g. in WSL)
"""
import argparse, json, subprocess, sys, tempfile, zipfile, pathlib, datetime
from . import refbuild, symbols, patch, recomp, emuscan, rsp, saveid, build, rom as romlib
from .expand import expand, collapse, Codecs, blocks_from_build, blocks_from_yay0_scan

FORMAT = 3

def cmd_reference(a):
    p = refbuild.load_profile(a.profile)
    r = refbuild.build_reference(p, a.vanilla, source=a.source)
    print(f'reference ROM: {r}\nsha1: {romlib.sha1(r.read_bytes())}')

def cmd_create(a):
    prof = refbuild.load_profile(a.profile)
    if a.target == 'emulator' and not a.emulator: sys.exit('--target emulator needs --emulator <profile>')
    if a.target == 'console' and a.emulator: sys.exit('--emulator only applies with --target emulator')
    try:
        save_id = saveid.check(a.save_id) if a.save_id else saveid.save_id(a.name)
    except ValueError as e:
        sys.exit(str(e))
    if a.save_format < 1: sys.exit('--save-format must be 1 or more')
    ref_path = refbuild.build_reference(prof, a.vanilla, source=a.source)
    ref = ref_path.read_bytes(); hack = open(a.hack, 'rb').read(); hdr = romlib.header(hack)
    # function boundaries
    secs = None; data_syms = {}; rsp_syms = {}
    if a.elf:
        funcs = symbols.from_elf(a.elf); sym_source = 'elf'
        secs = symbols.code_sections(a.elf, hdr['entry'])
        data_syms = symbols.data_symbols(a.elf, recomp.DETECT_DATA)
        rsp_syms = symbols.data_symbols(a.elf, rsp.SYMBOLS, types=(0, 1))
    else:
        cm = symbols.from_crash_map(hack)
        if not cm: sys.exit('no --elf given and the ROM has no embedded HackerSM64 symbol map; pass --elf')
        funcs = cm['functions']; sym_source = 'crash_map'
        rsp_syms = {}
    # patch in the decompressed domain against the reference build
    codecs = Codecs(refbuild.tools_dir(prof))
    ref_x, _ = expand(ref, blocks_from_build(refbuild.build_dir(prof), ref, codecs)[0], codecs)
    if a.build_dir:
        blocks, kept = blocks_from_build(a.build_dir, hack, codecs)
    else:
        blocks, kept = blocks_from_yay0_scan(hack, codecs)
        print('note: no --build-dir; only Yay0 blocks can be expanded')
    hack_x, layout = expand(hack, blocks, codecs)
    with tempfile.TemporaryDirectory() as td:
        a_, b_, pp = (pathlib.Path(td) / n for n in ('ref.x', 'hack.x', 'hack.bps'))
        a_.write_bytes(ref_x); b_.write_bytes(hack_x)
        r = subprocess.run([str(refbuild.flips(prof, source=a.source)), '--create', '--bps-delta', str(a_), str(b_), str(pp)],
                           capture_output=True, text=True)
        if not pp.exists(): sys.exit(f'flips failed: {r.stdout}{r.stderr}')
        bps = pp.read_bytes()
    scan = patch.literal_scan(bps, hack_x, ref_x)
    scan['blocks_kept_compressed'] = len(kept)
    # shipped bytes inside compressed blocks we could not expand can't be checked: count them as unverified
    unexp = []
    for k in kept:
        c = pathlib.Path(k).read_bytes() if isinstance(k, str) and pathlib.Path(k).exists() else None
        off = hack.find(c) if c else -1
        if off >= 0: unexp.append((off, off + len(c)))
    # map ROM ranges to expanded-stream ranges via the layout (raw entries keep ROM bytes 1:1)
    rp = xp = 0; spans = []
    for e in layout:
        n_rom = e['len'] if e['kind'] == 'raw' else e['rom_len']
        if e['kind'] == 'raw':
            for s0, e0 in unexp:
                lo, hi = max(s0, rp), min(e0, rp + n_rom)
                if lo < hi: spans.append((xp + lo - rp, xp + hi - rp))
        rp += n_rom; xp += e['len']
    lit = [(o, o + n) for kind, o, n in patch.bps_actions(bps)['actions'] if kind == 'literal']
    scan['unverified_bytes'] = sum(max(0, min(b, d) - max(a, c)) for a, b in lit for c, d in spans)
    scan['codecs'] = sorted({c for _, _, c in blocks})
    meta = {
        'format': FORMAT, 'name': a.name, 'profile': prof['id'],
        # players' save folder; the same across releases of the hack (hackpack/saveid.py)
        'save_id': save_id,
        # raised by the hacker in a release whose saves are incompatible with earlier ones; the launcher then
        # moves players' old saves aside instead of loading them
        'save_format': a.save_format,
        'reference_sha1': romlib.sha1(ref), 'hack_sha1': romlib.sha1(hack), 'rom_header': hdr,
        'created': datetime.date.today().isoformat(),
        'symbols': {'source': sym_source, 'count': len(funcs)},
        'leak_scan': scan,
        # what HackerSM64's emulator detection sees in the PC port: 'console' or an emulator profile id
        'target': 'console' if a.target == 'console' else a.emulator,
        'recomp_data': {k: f'0x{v:08X}' for k, v in data_syms.items()},
        'rsp_symbols': {k: f'0x{v:08X}' for k, v in rsp_syms.items()},
    }
    with zipfile.ZipFile(a.output, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('hackpack.json', json.dumps(meta, indent=2))
        z.writestr('layout.json', json.dumps(layout))
        z.writestr('patch.bps', bps)
        z.writestr('functions.txt', ''.join(f'{v:08x} {s:x} {n}\n' for v, s, n in funcs))
        if secs: z.writestr('recomp/hack.syms.toml', symbols.syms_toml(secs))   # N64Recomp symbol file (ROM mode)
    print(f"package: {a.output}  ({pathlib.Path(a.output).stat().st_size} bytes)")
    print(f"save ID: {save_id}  (players' saves live here; keep it the same in every release, --save-id to pin it)")
    print(f"save format: {a.save_format}  (raise it with --save-format in a release that can't load older saves)")
    print(f"patch: {len(bps)} bytes; new bytes {scan['literal_bytes']} in {scan['literal_runs']} runs; "
          f"functions {len(funcs)} (from {sym_source})")
    print(f"leak scan: {scan['base_content_in_literals']} shipped bytes match reference content; "
          f"{len(kept)} compressed blocks could not be expanded; codecs {scan['codecs']}")
    if scan['unverified_bytes']:
        print(f"WARNING: {scan['unverified_bytes']} shipped bytes are inside compressed blocks that could not be "
              f"expanded, so they may contain base-game data")
    for k in kept[:5]: print('  not expanded:', k)

def cmd_verify(a):
    with zipfile.ZipFile(a.package) as z:
        meta = json.loads(z.read('hackpack.json')); bps = z.read('patch.bps')
        if meta.get('format') != FORMAT: sys.exit(f"package format {meta.get('format')} not supported")
        layout = json.loads(z.read('layout.json'))
    prof = refbuild.load_profile(meta['profile'])
    ref_path = refbuild.build_reference(prof, a.vanilla, source=a.source)
    if romlib.sha1(ref_path.read_bytes()) != meta['reference_sha1']:
        sys.exit('reference build differs from the one the package was made against')
    codecs = Codecs(refbuild.tools_dir(prof)); ref = ref_path.read_bytes()
    ref_x, _ = expand(ref, blocks_from_build(refbuild.build_dir(prof), ref, codecs)[0], codecs)
    with tempfile.TemporaryDirectory() as td:
        pp, rx, hx = (pathlib.Path(td) / n for n in ('p.bps', 'ref.x', 'hack.x'))
        pp.write_bytes(bps); rx.write_bytes(ref_x)
        subprocess.run([str(refbuild.flips(prof, source=a.source)), '--apply', str(pp), str(rx), str(hx)], capture_output=True)
        got = romlib.sha1(collapse(hx.read_bytes(), layout, codecs)) if hx.exists() else None
    print('OK: rebuilt the hack ROM exactly' if got == meta['hack_sha1'] else f'MISMATCH: {got} != {meta["hack_sha1"]}')
    sys.exit(0 if got == meta['hack_sha1'] else 1)

def cmd_emulators(a):
    prof = refbuild.load_profile(a.profile)
    groups, found = emuscan.scan(a.hack_source, prof.get('emutest_family', '2.1'))
    print('emulator checks in the source:', ', '.join(sorted(found)) or 'none')
    for g in groups:
        print(f"  {g[0]:<18} {emuscan.label(g)}")

def main():
    if sys.argv[1:2] == ['gui']:
        from . import gui
        return gui.main()
    ap = argparse.ArgumentParser(prog='hackpack')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('reference', 'create', 'verify', 'emulators'):
        s = sub.add_parser(name)
        if name != 'emulators':
            s.add_argument('--vanilla', required=True, help='your Super Mario 64 (USA) .z64')
            s.add_argument('--source', help='local HackerSM64 git mirror instead of the profile URL')
        if name != 'verify': s.add_argument('--profile', required=True)
        if name == 'create':
            s.add_argument('--hack', required=True); s.add_argument('--elf'); s.add_argument('--target', choices=['console', 'emulator'], default='console', help='what the hack detects it is running on in the PC port (HackerSM64 emulator detection)'); s.add_argument('--emulator', choices=[k for k in recomp.EMULATORS if k != 'console'], help='with --target emulator: which emulator the hack sees (profiles/emulators.toml)'); s.add_argument('--build-dir', help='the hack\'s build/us_n64 (enables all compression modes)'); s.add_argument('--name', required=True); s.add_argument('--save-id', help='folder for players\' saves, kept the same across releases of the hack (default: derived from --name, without a trailing version)'); s.add_argument('--save-format', type=int, default=1, help='raise this (2, 3, ...) in a release that can\'t load saves from earlier releases; players\' old saves are then moved aside')
            s.add_argument('-o', '--output', required=True)
        if name == 'verify': s.add_argument('package')
        if name == 'emulators': s.add_argument('--hack-source', required=True, help='the hack\'s HackerSM64 source tree')
    s = sub.add_parser('rom', help='rebuild the hack ROM from a package and your vanilla ROM')
    s.add_argument('package'); s.add_argument('--vanilla', required=True, help='your Super Mario 64 (USA) .z64')
    s.add_argument('--source', help='local HackerSM64 git mirror instead of the profile URL')
    s.add_argument('-o', '--output', required=True, help='where to write the hack ROM (.z64)')
    s = sub.add_parser('build', help='build a playable game from a package and your vanilla ROM')
    s.add_argument('package')
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument('--vanilla', help='your Super Mario 64 (USA) .z64')
    g.add_argument('--rom', help='a hack ROM already rebuilt with `hackpack rom` (e.g. in WSL on Windows)')
    s.add_argument('--source', help='local HackerSM64 git mirror instead of the profile URL')
    s.add_argument('-o', '--output', help='folder to put the game in (default: the current folder)')
    s.add_argument('--folder', action='store_true', help='on Linux, make a plain folder instead of an AppImage')
    a = ap.parse_args()
    {'reference': cmd_reference, 'create': cmd_create, 'verify': cmd_verify, 'emulators': cmd_emulators,
     'rom': build.cmd_rom, 'build': build.cmd_build}[a.cmd](a)

main()
