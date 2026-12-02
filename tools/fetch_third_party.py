#!/usr/bin/env python3
"""Fetch the third-party projects pinned in third_party.toml and apply this project's patches to them.

    python tools/fetch_third_party.py [--dest DIR]

For each project: clone it at the pinned commit with its submodules (or reuse an existing checkout at that commit),
then apply patches/<project>/*.patch in name order, and the patches named in `submodule_patches` inside those
submodules. Re-running is safe: patches already applied are recognised and skipped. A patch that neither applies nor
is already applied stops the script with its name: update or drop it (see third_party.toml).
"""
import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(repo, *args, check=True):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=check)


def fail(msg):
    sys.exit(f'error: {msg}')


def checkout(name, spec, dest):
    repo = dest / name
    if not repo.exists():
        print(f'{name}: cloning {spec["url"]}')
        subprocess.run(['git', 'clone', '--quiet', spec['url'], str(repo)], check=True)
    elif not (repo / '.git').exists():
        fail(f'{repo} exists but is not a git checkout')
    head = git(repo, 'rev-parse', 'HEAD', check=False).stdout.strip()
    if head != spec['commit']:
        if git(repo, 'status', '--porcelain', '--untracked-files=no').stdout.strip():
            fail(f'{repo} is at {head[:12]} with local changes; the pin is {spec["commit"][:12]}. '
                 'Fetch into a fresh directory, or reset this checkout yourself.')
        if git(repo, 'cat-file', '-e', spec['commit'] + '^{commit}', check=False).returncode:
            git(repo, 'fetch', '--quiet', 'origin')
        git(repo, 'checkout', '--quiet', '--detach', spec['commit'])
        print(f'{name}: at {spec["commit"][:12]}')
    else:
        print(f'{name}: already at {spec["commit"][:12]}')
    git(repo, 'submodule', 'update', '--init', '--recursive', '--quiet')
    return repo


def apply_patches(label, repo, patch_dir):
    patches = sorted((ROOT / 'patches' / patch_dir).glob('*.patch'))
    for p in patches:
        if git(repo, 'apply', '--check', str(p), check=False).returncode == 0:
            git(repo, 'apply', str(p))
            print(f'{label}: applied {p.name}')
        elif git(repo, 'apply', '--reverse', '--check', str(p), check=False).returncode == 0:
            print(f'{label}: {p.name} already applied')
        else:
            fail(f'{p.relative_to(ROOT)} does not apply to {label}. If the pin changed, update or drop this patch.')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--dest', type=Path, default=ROOT / '.cache' / 'third_party',
                    help='where the checkouts go (default: .cache/third_party)')
    a = ap.parse_args()
    pins = tomllib.loads((ROOT / 'third_party.toml').read_text())
    a.dest.mkdir(parents=True, exist_ok=True)
    for name, spec in pins.items():
        repo = checkout(name, spec, a.dest)
        if 'patches' in spec:
            apply_patches(name, repo, spec['patches'])
        for sub, patch_dir in spec.get('submodule_patches', {}).items():
            apply_patches(f'{name}/{sub}', repo / sub, patch_dir)
    print(f'third-party sources ready in {a.dest}')


if __name__ == '__main__':
    main()
