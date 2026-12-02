"""Inputs for N64Recomp (ROM + symbol-file mode): the symbol file and the recompiler config.

Generic fixes applied to every HackerSM64 hack:
- trap instructions (GCC's __builtin_trap on proven-NULL paths, emulator probes) N64Recomp can't translate:
  a trap that always fires (teq/tge/tgeu r,r) becomes `break` (still a crash, reported by the runtime),
  one that never fires (tne/tlt/tltu r,r) becomes `nop`. A data-dependent trap is left alone and fails loudly.
- emulator detection follows the hacker's target (package metadata; profiles/emulators.toml):
  * the RDP counter registers DPC_BUFBUSY/PIPEBUSY/TMEM (0xA4100014..1C) read as 1 for console, 0 otherwise.
    v2.0.9 decides console vs emulator from exactly these reads (the profiler also reads them; it just shows the
    constant).
  * v2.1.0+ (emutest.c): detect_emulator() is replaced, via a hook at its entry, by code that writes the profile's
    result (gEmulator / return value, gSystemCapabilities, gSupportsLibpl = 0). The probes never run.
- PROFILE_PATCHES: per-HackerSM64 code that can't run on PC (Wii VC binary blobs; Count-register emulator probe)."""
import json, struct

TRAP_FUNCT = {0x30: 'always', 0x31: 'always', 0x34: 'always',   # tge, tgeu, teq with rs == rt
              0x32: 'never', 0x33: 'never', 0x36: 'never'}      # tlt, tltu, tne with rs == rt
BREAK, NOP = 0x0000000D, 0x00000000

# names that may or may not exist in a given release; missing ones are dropped
# not recompiled; native versions live in runtime/hackrecomp_glue.c
IGNORED = ['osEepromReadVC', 'osEepromWriteVC', '__osEepStatusVC',    # Wii VC binary stubs (call vanilla addresses)
           'Propack_UnpackM1', 'Propack_UnpackM2',                    # hand-written RNC unpackers (store below sp)
           'osContStartReadDataEx', 'osContGetReadDataEx']            # raw SI controller reads -> runtime input
STUBS = ['pj64_get_count_factor_asm']                                # reads COP0 Count to fingerprint Project64

def trap_patches(rom, sections):
    out, unhandled = [], []
    for c in sections:
        for v, size, name in c['functions']:
            o = c['rom'] + v - c['vram']
            for i in range(0, size, 4):
                w, = struct.unpack('>I', rom[o + i:o + i + 4])
                if w >> 26 or (w & 0x3F) not in TRAP_FUNCT: continue
                rs, rt = (w >> 21) & 31, (w >> 16) & 31
                if rs != rt: unhandled.append((name, v + i)); continue
                out.append({'func': name, 'vram': v + i, 'value': BREAK if TRAP_FUNCT[w & 0x3F] == 'always' else NOP})
    return out, unhandled

# ---- spin-wait loops ----
# On the N64 a higher-priority thread preempts a busy-wait such as `while (gAudioFrameCount < 1) {}`. ultramodern
# runs game threads cooperatively, so such a loop would spin forever. A loop that only reads memory (no stores,
# calls or returns, and its load addresses fixed) can only end when another thread writes, so it gets a hook that
# waits up to 1 ms for an external event and lets any higher-priority thread run: what preemption would have done.
SPIN_MAX_WORDS = 8
LOADS = {0x20, 0x21, 0x23, 0x24, 0x25, 0x27, 0x37, 0x31, 0x35}          # lb lh lw lbu lhu lwu ld lwc1 ldc1
STORES = {0x28, 0x29, 0x2A, 0x2B, 0x2E, 0x3F, 0x39, 0x3D}               # sb sh swl sw swr sd swc1 sdc1
BRANCHES = {0x04, 0x05, 0x06, 0x07, 0x14, 0x15, 0x16, 0x17}            # beq bne blez bgtz (+likely)
SPIN_HOOK = 'yield_self_1ms(rdram);'


def _gpr_written(w):
    op = w >> 26
    if op == 0:
        f = w & 0x3F
        return None if f in (0x08, 0x0C, 0x0D, 0x0F) else (w >> 11) & 31   # jr syscall break sync write nothing
    if op in LOADS - {0x31, 0x35} or 0x08 <= op <= 0x0F or op in (0x18, 0x19):   # GPR loads, immediates, lui, daddi(u)
        return (w >> 16) & 31
    return None


def _gprs_read(w):
    op = w >> 26
    rs, rt = (w >> 21) & 31, (w >> 16) & 31
    if op == 0: return {rs, rt}
    if op in (0x04, 0x05, 0x14, 0x15): return {rs, rt}                  # beq bne (+likely)
    if op == 0x0F or op == 0x11: return set()                            # lui; COP1 works on FP registers
    if op in STORES: return {rs, rt}
    return {rs}                                                          # immediates, loads (base), blez/bgtz, REGIMM


def _is_exit(w):
    op = w >> 26
    return op in (0x02, 0x03) or (op == 0 and (w & 0x3F) in (0x08, 0x09, 0x0C, 0x0D))   # j jal jr jalr syscall break


def spin_hooks(rom, sections, skip=()):
    """[{func, before_vram, text}] for every polling loop (see above), keyed at the loop head."""
    out = []
    for c in sections:
        for v, size, name in c['functions']:
            if name in skip: continue
            o = c['rom'] + v - c['vram']
            words = [struct.unpack('>I', rom[o + i:o + i + 4])[0] for i in range(0, size, 4)]
            heads = set()
            for i, w in enumerate(words):
                op = w >> 26
                if not (op in BRANCHES or (op == 1 and (w >> 16) & 31 in (0, 1, 2, 3))): continue
                off = (w & 0xFFFF) - ((w & 0x8000) << 1)
                t = i + 1 + off
                if not (0 < t <= i) or i - t + 2 > SPIN_MAX_WORDS or i + 1 >= len(words): continue
                body = words[t:i] + [words[i + 1]]                 # loop body and the delay slot
                if any(_is_exit(b) or b >> 26 in STORES for b in body): continue
                loads = [b for b in body if b >> 26 in LOADS]
                if not loads: continue
                written = {_gpr_written(b) for b in body} - {None, 0}
                if any((b >> 21) & 31 in written for b in loads): continue   # walks memory: an ordinary loop
                # nothing may carry over between iterations (a counter, an accumulator): in a poll every value is
                # re-read each time round. Execution order: body, branch (reads its operands), delay slot.
                defined, carried = set(), False
                for b in words[t:i + 2]:
                    if (_gprs_read(b) - {0}) & (written - defined): carried = True; break
                    d = _gpr_written(b)
                    if d: defined.add(d)
                if carried: continue
                if t not in heads:
                    heads.add(t)
                    out.append({'func': name, 'before_vram': v + 4 * t, 'text': SPIN_HOOK})
    return out


DPC_COUNTERS = {0x14, 0x18, 0x1C}

TARGETS = {'console': 1, 'emulator': 0}

def dpc_patches(rom, sections, target='console'):
    """`lw rt, 0x14/0x18/0x1C(base)` where base was loaded with `lui base, 0xA410` in the same function
    -> `ori rt, $zero, <1 for console, 0 for emulator>`. (Any such lui in the function counts: it is often in a branch delay slot.)"""
    out = []
    for c in sections:
        for v, size, name in c['functions']:
            o = c['rom'] + v - c['vram']
            words = [struct.unpack('>I', rom[o + i:o + i + 4])[0] for i in range(0, size, 4)]
            dpc_regs = {(w >> 16) & 31 for w in words if w >> 26 == 0x0F and w & 0xFFFF == 0xA410}
            for i, w in enumerate(words):
                if w >> 26 == 0x23 and (w >> 21) & 31 in dpc_regs and w & 0xFFFF in DPC_COUNTERS:
                    rt = (w >> 16) & 31
                    out.append({'func': name, 'vram': v + 4 * i, 'value': (0x0D << 26) | (rt << 16) | TARGETS[target]})
    return out

import tomllib, pathlib
EMULATORS = tomllib.load(open(pathlib.Path(__file__).resolve().parent.parent / 'profiles' / 'emulators.toml', 'rb'))
DETECT_DATA = ['gEmulator', 'gSupportsLibpl', 'gSystemCapabilities']   # data symbols the hook writes

def detect_hook(sections, family, target, data):
    """N64Recomp hook replacing detect_emulator() with the profile's result, or None (family 2.0 / not present)."""
    fn = next(((v, n) for c in sections for v, _, n in c['functions'] if n == 'detect_emulator'), None)
    if family == '2.0' or not fn: return None
    prof = EMULATORS[target]
    W = lambda name: f'MEM_W(0, (gpr)(int32_t)0x{data[name]:08X})'
    B = lambda name: f'MEM_B(0, (gpr)(int32_t)0x{data[name]:08X})'
    if family == '2.1':
        if 'gEmulator' not in data: raise ValueError('detect_emulator() found but gEmulator is not in the symbols')
        text = f'{W("gEmulator")} = 0x{prof["family_2_1"]:X};'
        if 'gSupportsLibpl' in data: text += f' {B("gSupportsLibpl")} = 0;'
    elif family == '2.4':
        if 'gSystemCapabilities' not in data: raise ValueError('detect_emulator() found but gSystemCapabilities is not in the symbols')
        r = prof['family_2_4']
        text = f'{W("gSystemCapabilities")} |= 0x{r["caps"]:X}; ctx->r2 = 0x{r["emulator"]:X};'
    else:
        raise ValueError(f'unknown emutest family {family!r}')
    return {'func': fn[1], 'before_vram': fn[0], 'text': f'/* HackRecomp: emulator profile "{target}" */ {text} return;'}

def config(rom, sections, entry, target='console', family='2.1', data=None, syms_name='hack.syms.toml', rom_name='hack.z64', out_dir='RecompiledFuncs'):
    names = {n for c in sections for _, _, n in c['functions']}
    traps, unhandled = trap_patches(rom, sections)
    if target not in EMULATORS: raise ValueError(f'unknown emulator profile {target!r}')
    dpc = dpc_patches(rom, sections, 'console' if target == 'console' else 'emulator')
    hook = detect_hook(sections, family, target, data or {})
    spins = [h for h in spin_hooks(rom, sections, skip=set(IGNORED) | set(STUBS))
             if not hook or (h['func'], h['before_vram']) != (hook['func'], hook['before_vram'])]
    L = ['[input]', f'entrypoint = 0x{entry:08X}', f'symbols_file_path = "{syms_name}"', f'rom_file_path = "{rom_name}"',
         f'output_func_path = "{out_dir}"', 'functions_per_output_file = 200',
         'recomp_include = "#include \\"hackrecomp_recomp.h\\""', '', '[patches]',
         f'ignored = {json.dumps([n for n in IGNORED if n in names])}',
         f'stubs = {json.dumps([n for n in STUBS if n in names])}', '']
    for t in traps + dpc:
        L += ['[[patches.instruction]]', f'func = "{t["func"]}"', f'vram = 0x{t["vram"]:08X}', f'value = 0x{t["value"]:08X}', '']
    for h in ([hook] if hook else []) + spins:
        L += ['[[patches.hook]]', f'func = "{h["func"]}"', f'before_vram = 0x{h["before_vram"]:08X}',
              f'text = {json.dumps(h["text"])}', '']
    return '\n'.join(L), {'trap_patches': len(traps), 'dpc_patches': len(dpc), 'unhandled_traps': unhandled,
                          'detect_hook': hook['text'] if hook else None,
                          'spin_hooks': [(h['func'], h['before_vram']) for h in spins]}

def write_externs(out_dir):
    """After N64Recomp: declare every runtime-provided function (`*_recomp`) the generated code calls, in
    <out_dir>/recomp_externs.h (hackrecomp_recomp.h includes it). Returns the names."""
    import re
    out = pathlib.Path(out_dir); names = set()
    for f in out.glob('*.c'):
        names |= set(re.findall(r'\b(\w+_recomp)\(rdram, ctx\)', f.read_text()))
    (out / 'recomp_externs.h').write_text(
        '/* generated by hackpack: runtime-provided functions called by the recompiled code */\n#pragma once\n'
        '#ifdef __cplusplus\nextern "C" {\n#endif\n'
        + ''.join(f'void {n}(uint8_t* rdram, recomp_context* ctx);\n' for n in sorted(names))
        + '#ifdef __cplusplus\n}\n#endif\n')
    return sorted(names)
