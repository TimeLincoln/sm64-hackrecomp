"""Narrow the emulator choices to the ones a hack's source can tell apart.

Reads the hack's source tree (on the hacker's machine; nothing is shipped): every EMU_* / SUPPORTS_* name and
gIsConsole the code mentions is a check, with its value taken from the hack's own src/game/emutest.h. Emulator
profiles that every check treats the same are merged into one choice. Detection itself (emutest.c/.h) is skipped;
code in disabled #ifdef blocks still counts, which can only add choices, never hide a real difference."""
import pathlib, re
from .recomp import EMULATORS

SKIP = {'emutest.c', 'emutest.h'}
SOURCE_DIRS = ['src', 'include', 'levels', 'actors', 'bin', 'lib', 'enhancements']
NAME = re.compile(r'\b(EMU_[A-Z0-9_]+|SUPPORTS_[A-Z0-9_]+|gIsConsole)\b')


def _strip_comments(text):
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    return re.sub(r'//[^\n]*', ' ', text)


def _enum(text, name):
    """{member: value} for `enum <name> { ... }`; values may use hex, shifts, | and earlier members."""
    m = re.search(r'enum\s+' + name + r'\s*\{(.*?)\}', text, re.S)
    if not m: return {}
    vals, nxt = {}, 0
    for item in m.group(1).split(','):
        item = item.strip()
        if not item: continue
        k, _, expr = item.partition('=')
        k = k.strip()
        if expr.strip():
            e = expr.strip()
            for n, v in sorted(vals.items(), key=lambda x: -len(x[0])): e = re.sub(r'\b' + n + r'\b', str(v), e)
            if not re.fullmatch(r'[0-9xXa-fA-F()<>|&\s]+', e): continue
            nxt = eval(e, {'__builtins__': {}})        # digits and bit operators only (checked above)
        vals[k] = nxt; nxt += 1
    return vals


def scan(source_dir, family):
    """Groups of emulator profile ids (console first) that the hack's checks can't tell apart, plus the checks
    found ({name: [files]}). Family '2.0' has no per-emulator detection: one group for all emulators."""
    src = pathlib.Path(source_dir)
    emus = [k for k in EMULATORS if k != 'console']
    if family == '2.0':
        return [['console'], emus], {}
    header = src / 'src' / 'game' / 'emutest.h'
    if not header.exists():
        raise FileNotFoundError(f'{header} not found: is {src} a HackerSM64 source tree?')
    h = _strip_comments(header.read_text(errors='replace'))
    emu_vals, cap_vals = _enum(h, 'Emulator'), _enum(h, 'SystemCapabilities')

    found = {}
    for d in SOURCE_DIRS:
        for f in (src / d).rglob('*') if (src / d).is_dir() else []:
            if f.suffix not in ('.c', '.h', '.inc', '.s') or f.name in SKIP or 'build' in f.parts: continue
            for n in set(NAME.findall(_strip_comments(f.read_text(errors='replace')))):
                found.setdefault(n, []).append(str(f.relative_to(src)))

    emu_masks, cap_masks = set(), set()
    for n in found:
        if n == 'gIsConsole': emu_masks.add(emu_vals.get('EMU_CONSOLE', 0))
        elif n in emu_vals: emu_masks.add(emu_vals[n])
        elif n in cap_vals: cap_masks.add(cap_vals[n])
    emu_masks.discard(0); cap_masks.discard(0)

    def result(pid):
        p = EMULATORS[pid]
        if family == '2.1': return p['family_2_1'], 0
        if family == '2.4': return p['family_2_4']['emulator'], p['family_2_4']['caps']
        raise ValueError(f'unknown emutest family {family!r}')

    def signature(pid):
        e, c = result(pid)
        return (tuple(bool(e & m) for m in sorted(emu_masks)), tuple(bool(c & m) for m in sorted(cap_masks)))

    groups = {}
    for pid in ['console'] + emus:
        groups.setdefault(signature(pid), []).append(pid)
    ordered = sorted(groups.values(), key=lambda g: (g[0] != 'console', (['console'] + emus).index(g[0])))
    return ordered, found


def label(group):
    return ' / '.join(EMULATORS[p]['label'] for p in group)
