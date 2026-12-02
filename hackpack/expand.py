"""Decompressed-domain ROM representation, for any HackerSM64 compression mode.

Blocks come from a build directory (every compressed segment X.szp next to its uncompressed X.bin, located in
the ROM by exact match), or, without one, from scanning the ROM for Yay0 blocks. A block is expanded only if
one of the reference tree's own compressors reproduces its exact bytes; the codec is recorded per block.

expand(rom, blocks) -> (stream, layout);  collapse(stream, layout, codecs) -> rom (each block re-checked by hash)."""
import os, subprocess, tempfile, hashlib, pathlib
from .rom import yay0_blocks

# codec -> argv template ({i} input .bin, {o} output); tried in this order when identifying a block's codec
CODECS = {
    'yay0':  ['slienc', '{i}', '{o}'],
    'lz4t':  ['lz4tpack', '{i}', '{o}'],
    'deflate': ['deflatepack', '{i}', '{o}'],
    'mio0':  ['mio0', '{i}', '{o}'],
    'rnc1':  ['rncpack', 'p', '{i}', '{o}', '-m1'],
    'rnc2':  ['rncpack', 'p', '{i}', '{o}', '-m2'],
}

class Codecs:
    def __init__(self, tools_dir):
        self.tools = pathlib.Path(tools_dir); self.td = tempfile.TemporaryDirectory()
        self.available = [c for c, argv in CODECS.items() if (self.tools / argv[0]).exists()]
    def encode(self, codec, data):
        # relative names in a scratch cwd: rncpack silently ignores arguments that start with '/'
        d = self.td.name; i, o = 'in.bin', 'out.bin'
        with open(os.path.join(d, i), 'wb') as f: f.write(data)
        if os.path.exists(os.path.join(d, o)): os.remove(os.path.join(d, o))
        argv = [str(self.tools.resolve() / CODECS[codec][0])] + [a.format(i=i, o=o) for a in CODECS[codec][1:]]
        r = subprocess.run(argv, capture_output=True, cwd=d)
        if r.returncode or not os.path.exists(os.path.join(d, o)): return None
        with open(os.path.join(d, o), 'rb') as f: return f.read()
    def identify(self, data, compressed, hint=None):
        for c in ([hint] if hint else []) + [c for c in self.available if c != hint]:
            if self.encode(c, data) == compressed: return c
        return None

def blocks_from_build(build_dir, rom, codecs):
    """[(rom_offset, data, codec)] for each X.szp with a sibling X.bin found verbatim in the ROM."""
    out = []; hint = None; unmatched = []
    for szp in sorted(pathlib.Path(build_dir).rglob('*.szp')):
        b = szp.with_suffix('.bin')
        if not b.exists(): continue
        comp = szp.read_bytes(); off = rom.find(comp)
        if off < 0 or rom.find(comp, off + 1) >= 0: unmatched.append(str(szp)); continue
        data = b.read_bytes(); codec = codecs.identify(data, comp, hint)
        if not codec: unmatched.append(str(szp)); continue
        hint = codec; out.append((off, data, codec))
    return sorted(out), unmatched

def blocks_from_yay0_scan(rom, codecs):
    out = []
    for off, _, data in yay0_blocks(rom):
        c = codecs.encode('yay0', data)
        if c and rom[off:off + len(c)] == c: out.append((off, data, 'yay0'))
    return out, []

def expand(rom, blocks, codecs):
    stream = bytearray(); layout = []; pos = 0
    for off, data, codec in blocks:
        if off < pos: continue
        c = codecs.encode(codec, data)
        if off > pos:
            layout.append({'kind': 'raw', 'len': off - pos}); stream += rom[pos:off]
        layout.append({'kind': codec, 'len': len(data), 'rom_len': len(c), 'sha1': hashlib.sha1(c).hexdigest()})
        stream += data; pos = off + len(c)
    if pos < len(rom):
        layout.append({'kind': 'raw', 'len': len(rom) - pos}); stream += rom[pos:]
    return bytes(stream), layout

def collapse(stream, layout, codecs):
    rom = bytearray(); p = 0
    for e in layout:
        chunk = stream[p:p + e['len']]; p += e['len']
        if len(chunk) != e['len']: raise ValueError('expanded stream is shorter than its layout')
        if e['kind'] == 'raw':
            rom += chunk; continue
        c = codecs.encode(e['kind'], chunk)
        if c is None or len(c) != e['rom_len'] or hashlib.sha1(c).hexdigest() != e['sha1']:
            raise ValueError(f"{e['kind']} block does not recompress identically (compressor version differs?)")
        rom += c
    if p != len(stream): raise ValueError('expanded stream is longer than its layout')
    return bytes(rom)
