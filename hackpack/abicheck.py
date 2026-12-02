"""Developer tool: copy N64Recomp output with every call wrapped in a calling-convention check.

    python -m hackpack.abicheck <RecompiledFuncs> <out dir>

After each call the caller's s0-s7, fp and sp must be unchanged (o32 callee-saved). The first call that breaks
this stops the program and names the callee and the caller, which pinpoints recompilation or runtime bugs that
otherwise surface much later as a bad pointer."""
import pathlib, re, shutil, sys

CALL = re.compile(r'^(\s+)((?:\w+|LOOKUP_FUNC\([^;]*?\)))\(rdram, ctx\);$', re.M)


def convert(src_dir, out_dir):
    src, out = pathlib.Path(src_dir), pathlib.Path(out_dir)
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(src, out, symlinks=False)
    n = 0
    for f in out.glob('funcs_*.c'):
        text = f.read_text()
        text, k = CALL.subn(lambda m: f'{m.group(1)}HACKRECOMP_ABI_CALL({m.group(2)}(rdram, ctx), "{m.group(2)}");', text)
        f.write_text('#include "hackrecomp_abicheck.h"\n' + text)
        n += k
    return n


if __name__ == '__main__':
    print(convert(sys.argv[1], sys.argv[2]), 'calls wrapped')
