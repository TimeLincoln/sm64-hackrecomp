"""BPS parsing, and a scan for base-game content shipped as literal bytes in a patch."""
import struct
from .rom import yay0_blocks

def bps_actions(p):
    if p[:4] != b'BPS1': raise ValueError('not a BPS patch')
    i = 4
    def num():
        nonlocal i
        d = 0; s = 1
        while True:
            x = p[i]; i += 1; d += (x & 0x7F) * s
            if x & 0x80: return d
            s <<= 7; d += s
    src, tgt, ml = num(), num(), num(); i += ml
    out = sp = tp = 0; acts = []
    while i < len(p) - 12:
        d = num(); cmd, ln = d & 3, (d >> 2) + 1
        if cmd == 1: acts.append(('literal', out, ln)); i += ln
        elif cmd == 0: acts.append(('source_read', out, ln))
        else:
            o = num(); o = -(o >> 1) if o & 1 else (o >> 1)
            if cmd == 2: sp += o; sp += ln; acts.append(('source_copy', out, ln))
            else: tp += o; tp += ln; acts.append(('target_copy', out, ln))
        out += ln
    return {'source_size': src, 'target_size': tgt, 'actions': acts}

def shingles(b, k=16, step=8):
    return {b[i:i + k] for i in range(0, max(0, len(b) - k), step)}

def leak_scan(patch, hack_rom, base_roms):
    """Estimate how many literal (shipped) patch bytes are compressed base-game content.
    base_roms: ROMs whose decompressed Yay0 content counts as 'not the hacker's' (the reference build)."""
    acts = bps_actions(patch)['actions']
    lit = [(o, o + n) for k, o, n in acts if k == 'literal']
    lit_total = sum(e - s for s, e in lit)
    base = set()
    for r in base_roms:
        for _, _, d in yay0_blocks(r): base |= shingles(d)
    def lit_overlap(a, b):
        return sum(max(0, min(b, e) - max(a, s)) for s, e in lit)
    blocks = []; in_blocks = 0; derived = 0.0
    for off, clen, data in yay0_blocks(hack_rom):
        lo = lit_overlap(off, off + clen)
        if not lo: continue
        sh = shingles(data); share = len(sh & base) / max(1, len(sh))
        in_blocks += lo; derived += lo * share
        blocks.append({'offset': off, 'compressed': clen, 'literal': lo, 'base_share': round(share, 3)})
    return {'literal_bytes': lit_total, 'literal_in_compressed_blocks': in_blocks,
            'literal_elsewhere': lit_total - in_blocks,
            'est_base_content_in_literals': int(derived), 'blocks': blocks}

def literal_scan(patch, target_stream, base_stream, k=24):
    """Shipped (literal) bytes of a patch over expanded streams, and how many of them also occur in the base
    (reference) content in runs of >= k bytes, i.e. base data the patch carries instead of copying."""
    acts = bps_actions(patch)['actions']
    lit = [(o, n) for kind, o, n in acts if kind == 'literal']
    index = {base_stream[i:i + 16] for i in range(0, len(base_stream) - 16, 8)}
    matched = 0
    for o, n in lit:
        seg = target_stream[o:o + n]; covered = bytearray(len(seg))
        for i in range(0, len(seg) - 16 + 1):
            if seg[i:i + 16] in index:
                for j in range(i, i + 16): covered[j] = 1
        # only count runs long enough to be real copies, not coincidences
        run = 0
        for c in bytes(covered) + b'\0':
            if c: run += 1
            else:
                if run >= k: matched += run
                run = 0
    return {'literal_bytes': sum(n for _, n in lit), 'literal_runs': len(lit), 'base_content_in_literals': matched}
