"""Build the reference ROM for a profile from public HackerSM64 source + the user's vanilla ROM."""
import subprocess, os, tomllib, pathlib
from .rom import sha1

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Old tool sources vs modern host compilers. armips gets gnu++11, which HackerSM64 itself switched to in v2.3.0.
HOST_TOOL_ARGS = ['CFLAGS=-I. -O2 -s -std=gnu17 -include stdint.h',
                  'armips_CFLAGS=-std=gnu++11 -fno-exceptions -fno-rtti -pipe']

def load_profile(pid):
    return tomllib.load(open(ROOT / 'profiles' / f'{pid}.toml', 'rb'))

def mips_gcc_bin(profile):
    p = os.environ.get(f"HACKPACK_MIPS_GCC{profile['gcc']}")
    if not p or not os.path.exists(os.path.join(p, 'mips-linux-gnu-gcc')):
        raise SystemExit(f"set HACKPACK_MIPS_GCC{profile['gcc']} to the bin/ dir of a mips-linux-gnu GCC {profile['gcc']}")
    return p

def run(cmd, cwd, env=None, log=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    if r.returncode: raise SystemExit(f"failed: {' '.join(cmd)} (in {cwd}); see {log.name if log else 'output'}")

def build_reference(profile, vanilla_path, cache=ROOT / '.cache', source=None, jobs=os.cpu_count()):
    if profile.get('unsupported'):
        raise SystemExit(f"profile {profile['id']} is not supported yet: {profile['unsupported']}")
    van = open(vanilla_path, 'rb').read()
    if sha1(van) != profile['vanilla_sha1']:
        raise SystemExit(f"{vanilla_path}: not a clean Super Mario 64 (USA) .z64 (sha1 {sha1(van)})")
    work = cache / 'ref' / profile['id']; rom = work / profile['rom_path']
    if rom.exists() and sha1(rom.read_bytes()) == profile.get('reference_sha1'):
        return rom
    cache.mkdir(parents=True, exist_ok=True); log = open(cache / f"ref-{profile['id']}.log", 'w')
    if not (work / '.git').exists():
        run(['git', 'clone', '-q', source or profile['repo'], str(work)], cache, log=log)
    run(['git', 'checkout', '-q', '--force', profile['commit']], work, log=log)
    run(['git', 'clean', '-qfdx'], work, log=log)
    (work / 'baserom.us.z64').symlink_to(os.path.abspath(vanilla_path))
    run(['make', '-C', 'tools', f'-j{jobs}', *HOST_TOOL_ARGS], work, log=log)
    env = dict(os.environ, PATH=mips_gcc_bin(profile) + os.pathsep + os.environ['PATH'])
    run(['make', f'-j{jobs}', *profile.get('make_args', [])], work, env=env, log=log)
    got = sha1(rom.read_bytes())
    if profile.get('reference_sha1') and got != profile['reference_sha1']:
        raise SystemExit(f"reference build is not reproducible: got {got}, expected {profile['reference_sha1']}")
    return rom

# One flips for every profile (BPS is stable; older releases don't ship flips). Built from Flips/ in this release.
FLIPS_FROM = ('https://github.com/HackerN64/HackerSM64.git', '9ef945296b2f56d11702a636e85f5543e2f07669')   # v2.3.0

def flips(profile=None, cache=ROOT / '.cache', source=None):
    out = cache / 'tools' / 'flips'
    if out.exists(): return out
    src = cache / 'tools' / 'flips-src'; src.mkdir(parents=True, exist_ok=True)
    repo = cache / 'tools' / 'flips-repo'
    if not repo.exists():
        run(['git', 'clone', '-q', '--no-checkout', str(source or FLIPS_FROM[0]), str(repo)], cache)
    arch = subprocess.run(['git', '-C', str(repo), 'archive', FLIPS_FROM[1], 'tools/FlipsSrc'],
                          capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(src)], input=arch, check=True)
    run(['g++', '-std=gnu++11', '-fopenmp', '-O2', '-s', '-o', str(out), str(src / 'tools/FlipsSrc/Flips.cpp')], cache)
    return out

def tools_dir(profile, cache=ROOT / '.cache'):
    return cache / 'ref' / profile['id'] / 'tools'

def build_dir(profile, cache=ROOT / '.cache'):
    return (cache / 'ref' / profile['id'] / profile['rom_path']).parent
