import hashlib, struct

def sha1(data): return hashlib.sha1(data).hexdigest()

def header(rom):
    if rom[:4] != b'\x80\x37\x12\x40':
        raise ValueError('not a big-endian .z64 ROM (convert .n64/.v64 first)')
    return {'title': rom[0x20:0x34].decode('ascii', 'replace').strip(),
            'game_id': rom[0x3B:0x3F].decode('ascii', 'replace'),
            'revision': rom[0x3F],
            'entry': struct.unpack('>I', rom[8:12])[0],
            'size': len(rom)}

def yay0_decode(src, off=0):
    """Decode a Yay0 block at src[off:]; returns (data, compressed_length)."""
    size, lnk, cpy = struct.unpack('>III', src[off + 4:off + 16])
    mp, lnk, cpy = off + 16, off + lnk, off + cpy
    out = bytearray(); bits = 0; mask = 0
    while len(out) < size:
        if bits == 0:
            mask = struct.unpack('>I', src[mp:mp + 4])[0]; mp += 4; bits = 32
        if mask & 0x80000000:
            out.append(src[cpy]); cpy += 1
        else:
            lk = struct.unpack('>H', src[lnk:lnk + 2])[0]; lnk += 2
            n = lk >> 12; back = (lk & 0xFFF) + 1
            if n == 0: n = src[cpy] + 18; cpy += 1
            else: n += 2
            for _ in range(n): out.append(out[-back])
        mask = (mask << 1) & 0xFFFFFFFF; bits -= 1
    return bytes(out[:size]), max(mp, lnk, cpy) - off

def yay0_blocks(rom):
    """[(offset, compressed_len, data)] for every decodable Yay0 block."""
    out = []; i = 0
    while (i := rom.find(b'Yay0', i)) >= 0:
        size, lnk, cpy = struct.unpack('>III', rom[i + 4:i + 16])
        if 0 < size < 0x800000 and 16 <= lnk <= cpy < 0x800000:
            try:
                data, clen = yay0_decode(rom, i); out.append((i, clen, data)); i += clen; continue
            except (IndexError, struct.error):
                pass
        i += 4
    return out
