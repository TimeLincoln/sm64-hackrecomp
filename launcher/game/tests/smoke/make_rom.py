"""Writes a 1 MB stand-in ROM (an N64 header and zeros) for building the smoke-test game; it contains no game data."""
import struct, sys
rom = bytearray(0x100000)
rom[0:4] = bytes.fromhex('80371240')                       # .z64 byte order
rom[8:12] = struct.pack('>I', 0x80000400)                  # entry point
rom[0x20:0x34] = b'SMOKE TEST'.ljust(20)                   # internal name
open(sys.argv[1], 'wb').write(rom)
