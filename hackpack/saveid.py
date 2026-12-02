"""Save IDs: the folder a hack's saves and settings live in on the player's machine.

Derived from the hack's name so that every release of a hack shares one save folder. Trailing versions are dropped
only when they are clearly versions: "v1.2", "version 2", or three-part "1.0.3". Other numbers stay, since they are
often part of the name ("Mario 64", "Star Revenge 7.5"). The packager shows the ID; hackers can pin one with
--save-id, e.g. when their version numbers look like "1.1" or to keep saves across a rename."""
import hashlib, re

VALID = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
_VERSION = re.compile(r'[\s_-]*(?:v(?:er(?:sion)?)?\.?\s*\d+(?:\.\d+)*[a-z]?|\d+\.\d+\.\d+[a-z]?)\s*$', re.I)


def save_id(name):
    base = name.strip()
    while True:                                    # "Hack v1.2 (beta) 3.0" style tails, one at a time
        stripped = _VERSION.sub('', base)
        if stripped == base or not stripped.strip(): break
        base = stripped
    sid = re.sub(r'[^a-z0-9]+', '-', base.lower()).strip('-')[:64].strip('-')
    return sid or 'hack-' + hashlib.sha1(name.encode()).hexdigest()[:8]   # names with no ASCII letters/digits


def check(sid):
    if not VALID.fullmatch(sid):
        raise ValueError(f'save ID {sid!r}: use 1-64 lowercase letters, digits and dashes, starting with a letter or digit')
    return sid
