"""RSPRecomp configuration for the hack's audio microcode (aspMain).

The graphics microcode is emulated by RT64 and needs nothing here. The audio microcode is recompiled on the
player's machine from their rebuilt hack ROM; the package only carries the four boundary addresses below."""
import struct

SYMBOLS = ['aspMainTextStart', 'aspMainTextEnd', 'aspMainDataStart', 'aspMainDataEnd']
IMEM_TEXT = 0x04001080          # where the ucode text runs (after the 0x80-byte boot ucode)


def vram_to_rom(sections, vram):
    for s in sections:
        if s['vram'] <= vram < s['vram'] + s['size']:
            return s['rom'] + vram - s['vram']
    raise ValueError(f'0x{vram:08X} is not inside a code section')


def jump_targets(text_size, data):
    """IMEM offsets of the command dispatch table: the longest run of word-aligned halfwords in the data that
    point inside the text. RSPRecomp needs them because the ucode dispatches commands with indirect jumps."""
    lo, hi = IMEM_TEXT & 0xFFFF, (IMEM_TEXT & 0xFFFF) + text_size
    runs, cur, prev = [], [], None
    for i in range(0, len(data) - 1, 2):
        h, = struct.unpack('>H', data[i:i + 2])
        if lo <= h < hi and h % 4 == 0:
            if cur and i != prev + 2: runs.append(cur); cur = []
            cur.append(h); prev = i
    if cur: runs.append(cur)
    if not runs or len(max(runs, key=len)) < 4:
        raise ValueError('audio microcode dispatch table not found')
    return sorted(set(max(runs, key=len)))         # RSPRecomp labels are IMEM offsets (0x1xxx)


def config(rom, rom_path, sections, syms, out_path='./aspMain.cpp'):
    """TOML text for RSPRecomp. `rom` is the rebuilt hack ROM, `syms` the SYMBOLS addresses."""
    missing = [n for n in SYMBOLS if n not in syms]
    if missing: raise ValueError('package lacks audio microcode symbols: ' + ', '.join(missing))
    ts, te = syms['aspMainTextStart'], syms['aspMainTextEnd']
    ds, de = syms['aspMainDataStart'], syms['aspMainDataEnd']
    text_rom, data_rom = vram_to_rom(sections, ts), vram_to_rom(sections, ds)
    targets = jump_targets(te - ts, rom[data_rom:data_rom + de - ds])
    return (f'text_offset = 0x{text_rom:X}\ntext_size = 0x{te - ts:X}\ntext_address = 0x{IMEM_TEXT:08X}\n'
            f'rom_file_path = "{rom_path}"\noutput_file_path = "{out_path}"\noutput_function_name = "aspMain"\n'
            f'extra_indirect_branch_targets = [{", ".join(f"0x{t:X}" for t in targets)}]\n')
