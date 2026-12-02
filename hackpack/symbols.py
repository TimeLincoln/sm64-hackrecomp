"""Function boundaries for the recompiler: from the hacker's ELF, or HackerSM64's embedded crash-screen map."""
import struct, bisect

def from_elf(path):
    e = open(path, 'rb').read()
    if e[:4] != b'\x7fELF' or e[4] != 1 or e[5] != 2:
        raise ValueError('expected a 32-bit big-endian MIPS ELF')
    shoff, = struct.unpack('>I', e[32:36]); shentsize, shnum, shstrndx = struct.unpack('>HHH', e[46:52])
    sh = [struct.unpack('>10I', e[shoff + i * shentsize:shoff + i * shentsize + 40]) for i in range(shnum)]
    funcs = []
    for s in sh:
        if s[1] != 2: continue                       # SHT_SYMTAB
        strtab = sh[s[6]]; so = strtab[4]
        for k in range(s[5] // 16):
            name_o, value, size, info, other, shndx = struct.unpack('>IIIBBH', e[s[4] + k * 16:s[4] + k * 16 + 16])
            if info & 0xF != 2 or size == 0: continue  # STT_FUNC with a size
            end = e.index(b'\0', so + name_o)
            funcs.append((value, size, e[so + name_o:end].decode()))
    return sorted(set(funcs))

def from_crash_map(rom):
    """HackerSM64 'map' table: {u32 addr, u32 name_off, u32 name_len, u32 0}[] followed by the name blob."""
    blob = rom.find(b'_mainSegmentStart\0')
    if blob < 0: return None
    ents = []; p = blob - 16
    while p > 0:
        a, o, l, z = struct.unpack('>4I', rom[p:p + 16])
        if z or not l or l > 200 or o > 0x100000: break
        ents.append((a, rom[blob + o:blob + o + l].decode('ascii', 'replace'))); p -= 16
    ents.reverse()
    names = {n: a for a, n in ents}
    text = [(names[f'_{s}SegmentStart'], names[f'_{s}SegmentTextEnd'])
            for s in ('main', 'engine', 'goddard') if f'_{s}SegmentStart' in names and f'_{s}SegmentTextEnd' in names]
    starts = sorted({a for a, _ in ents})
    funcs = []
    for a, n in ents:
        if n.startswith(('.', '_')) and 'Segment' in n: continue
        seg = next(((s, e) for s, e in text if s <= a < e), None)
        if not seg or n.startswith('.'): continue
        i = bisect.bisect_right(starts, a); nxt = min(starts[i] if i < len(starts) else seg[1], seg[1])
        funcs.append((a, nxt - a, n))
    return {'functions': funcs, 'segments': names}

def code_sections(path, entry=None):
    """CPU code sections of the ELF (executable, KSEG0) with their ROM offsets and the functions inside each:
    [{'name', 'rom', 'vram', 'size', 'functions': [(vram, size, name)]}]."""
    e = open(path, 'rb').read()
    phoff, shoff = struct.unpack('>II', e[28:36])
    phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack('>HHHHH', e[42:52])
    ph = [struct.unpack('>8I', e[phoff + i * phentsize:phoff + i * phentsize + 32]) for i in range(phnum)]
    sh = [struct.unpack('>10I', e[shoff + i * shentsize:shoff + i * shentsize + 40]) for i in range(shnum)]
    names = sh[shstrndx][4]
    def nm(o): return e[names + o:e.index(b'\0', names + o)].decode()
    out = []
    for s in sh:
        sname, stype, flags, addr, off, size = nm(s[0]), s[1], s[2], s[3], s[4], s[5]
        if stype != 1 or not flags & 4 or addr < 0x80000000 or not size: continue   # PROGBITS, SHF_EXECINSTR, KSEG0
        seg = next((p for p in ph if p[0] == 1 and p[2] <= addr < p[2] + p[4]), None)   # PT_LOAD containing it
        if not seg: continue
        out.append({'name': sname, 'rom': seg[3] + addr - seg[2], 'vram': addr, 'size': size, 'off': off, 'functions': []})
    # sized STT_FUNC symbols, plus global untyped symbols in code (hand-written asm: entry_point, libultra asm)
    # sized up to the next symbol; '_...Segment...' linker markers are skipped
    funcs = {v: (v, sz, n) for v, sz, n in from_elf(path)}
    # untyped globals count as code only if typed code calls them with jal (or they are the ELF entry point):
    # labels on data that sits in code sections (strings, fonts, RSP microcode) are never jal targets
    jal = {struct.unpack('>I', e[24:28])[0], entry}    # ELF entry and the ROM header's boot address
    for c in out:
        code = e[c['off']:c['off'] + c['size']]
        for i in range(0, len(code) - 3, 4):
            w, = struct.unpack('>I', code[i:i + 4])
            if w >> 26 == 3: jal.add(((c['vram'] + i) & 0xF0000000) | ((w & 0x3FFFFFF) << 2))
    asm = [(v, n) for v, n in _global_notype(e, sh)
           if v not in funcs and v in jal and 'Segment' not in n and not n.startswith('.')]
    starts = sorted(set(funcs) | {v for v, _ in asm})
    for v, n in asm:
        if v in funcs: continue
        sec = next((c for c in out if c['vram'] <= v < c['vram'] + c['size']), None)
        if not sec: continue
        i = bisect.bisect_right(starts, v)
        nxt = min(starts[i] if i < len(starts) else sec['vram'] + sec['size'], sec['vram'] + sec['size'])
        funcs[v] = (v, nxt - v, n)
    for v, sz, n in sorted(funcs.values()):
        sec = next((c for c in out if c['vram'] <= v < c['vram'] + c['size']), None)
        if sec and sz: sec['functions'].append((v, sz, n))
    return out

def _global_notype(e, sh):
    for s in sh:
        if s[1] != 2: continue
        so = sh[s[6]][4]
        for k in range(s[5] // 16):
            name_o, value, size, info, other, shndx = struct.unpack('>IIIBBH', e[s[4] + k * 16:s[4] + k * 16 + 16])
            if info & 0xF == 0 and info >> 4 == 1 and shndx:      # STT_NOTYPE, STB_GLOBAL, defined
                yield value, e[so + name_o:e.index(b'\0', so + name_o)].decode()

def c_names(sections):
    """Make function names valid, unique C identifiers in place (GCC clones are 'f.part.0'; statics can repeat),
    and rename any that would collide with the host C library (reserved_names.RESERVED) to '<name>_game'.
    Names N64Recomp already handles itself (runtime-provided, ignored or renamed) are left for it."""
    import re, collections
    from .reserved_names import RESERVED
    from .n64recomp_names import HANDLED
    count = collections.Counter(re.sub(r'\W', '_', n) for c in sections for _, _, n in c['functions'])
    for c in sections:
        fixed = []
        for v, sz, n in c['functions']:
            m = re.sub(r'\W', '_', n)
            if count[m] > 1: m = f'{m}_{v:08X}'
            if m in RESERVED and m not in HANDLED: m = f'{m}_game'
            fixed.append((v, sz, m))
        c['functions'] = fixed
    return sections

def syms_toml(sections):
    """N64Recomp symbol-file (ROM input mode) text for these sections."""
    c_names(sections)
    L = []
    for c in sections:
        L += ['[[section]]', f'name = "{c["name"]}"', f'rom = 0x{c["rom"]:08X}', f'vram = 0x{c["vram"]:08X}',
              f'size = 0x{c["size"]:X}', '', 'functions = [']
        L += [f'    {{ name = "{n}", vram = 0x{v:08X}, size = 0x{s:X} }},' for v, s, n in c['functions']]
        L += [']', '']
    return '\n'.join(L)

def data_symbols(path, names, types=(1,)):
    """{name: address} for the named defined symbols in the ELF: data objects (STT_OBJECT) by default; pass
    types=(0, 1) to also accept untyped labels such as the RSP microcode boundaries."""
    e = open(path, 'rb').read()
    shoff, = struct.unpack('>I', e[32:36]); shentsize, shnum, _ = struct.unpack('>HHH', e[46:52])
    sh = [struct.unpack('>10I', e[shoff + i * shentsize:shoff + i * shentsize + 40]) for i in range(shnum)]
    out = {}
    for s in sh:
        if s[1] != 2: continue
        so = sh[s[6]][4]
        for k in range(s[5] // 16):
            name_o, value, size, info, other, shndx = struct.unpack('>IIIBBH', e[s[4] + k * 16:s[4] + k * 16 + 16])
            if info & 0xF not in types or not shndx: continue          # wanted type, defined
            n = e[so + name_o:e.index(b'\0', so + name_o)].decode()
            if n in names: out[n] = value
    return out
