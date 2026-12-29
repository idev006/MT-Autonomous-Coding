"""Runtime seal on the filesystem (TD-017 rev 2 + R1, R3, R4).

`interpreter_roots()` names the trusted process's import roots by label: APP (the `mtac` package), SITE (the site
directories on sys.path), STDLIB (without the base install's own site-packages when that is not on sys.path), DLLS and
EXE (the top-level files of the base install and the venv's interpreter executables). `seal_runtime` writes
`runtime_seal.json`; `RuntimeSealChecker.check()` re-walks the roots and compares. Absolute paths never leave this
module: entries carry labels and relative paths only.

`UNSEALED_FOR_TESTS` is the explicit test seam of R3: compositions given it skip the check and say so in their
evidence. Product modules never name it (architecture test).
"""
import hashlib
import os
import sys
import sysconfig
from pathlib import Path

from mtac.domain.seal import UNSEALED, RuntimeSeal, SealCheck, SealEntry, compare, size_only
from mtac.ports.messages import ContractError

SEAL_FILE = 'runtime_seal.json'
_CHUNK = 1024 * 1024


class _Unsealed:
    """R3 sentinel: no seal check (tests, the P06 proof, lab tools); evidence must say so."""

    def __repr__(self):
        return 'UNSEALED_FOR_TESTS'


UNSEALED_FOR_TESTS = _Unsealed()


def interpreter_roots():
    """((label, root, recursive, exclude), ...) for the running interpreter."""
    import mtac
    on_path = {os.path.normcase(os.path.abspath(p)) for p in sys.path if p}
    paths = sysconfig.get_paths()
    site_dirs = sorted({os.path.abspath(paths['purelib']), os.path.abspath(paths['platlib'])})
    stdlib = Path(paths['stdlib'])
    base_site = stdlib / 'site-packages'
    exclude = () if os.path.normcase(str(base_site)) in on_path else (base_site,)
    roots = [('APP', Path(mtac.__file__).parent, True, ())]
    roots += [('SITE', Path(d), True, ()) for d in site_dirs]
    roots.append(('STDLIB', stdlib, True, exclude))
    dlls = Path(sys.base_prefix) / 'DLLs'
    if dlls.is_dir():
        roots.append(('DLLS', dlls, True, ()))
    roots.append(('EXE', Path(sys.base_prefix), False, ()))
    venv_scripts = Path(sys.executable).parent
    if os.path.normcase(str(venv_scripts)) != os.path.normcase(str(Path(sys.base_prefix))):
        roots.append(('EXE', venv_scripts, False, ()))
    return tuple(roots)


def _digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(_CHUNK), b''):
            h.update(chunk)
    return h.hexdigest()


def observe(roots):
    """SealEntry for every file under the roots (sorted). EXE roots are not recursive; their entries are named by
    the root's own folder name (`Scripts/python.exe`) so two EXE roots cannot collide. A link is recorded by its
    target text, so swapping it is a change."""
    out = {}
    for label, root, recursive, exclude in roots:
        root = Path(root)
        if not root.is_dir():
            continue
        skip = {os.path.normcase(str(Path(x))) for x in exclude}
        prefix = root.name + '/' if label == 'EXE' else ''
        if recursive:
            walker = os.walk(root, followlinks=False)
        else:
            walker = [(str(root), [], [p.name for p in root.iterdir() if not p.is_dir() or p.is_symlink()])]
        for dirpath, dirnames, filenames in walker:
            dirnames[:] = sorted(d for d in dirnames
                                 if os.path.normcase(os.path.join(dirpath, d)) not in skip)
            for name in filenames:
                p = Path(dirpath) / name
                rel = prefix + p.relative_to(root).as_posix()
                if p.is_symlink():
                    target = os.readlink(p)
                    entry = SealEntry(label, rel, len(target), hashlib.sha256(target.encode()).hexdigest())
                else:
                    size = p.stat().st_size
                    entry = SealEntry(label, rel, size, None if size_only(label, rel) else _digest(p))
                out[entry.key] = entry
    return tuple(out[k] for k in sorted(out))


def seal_runtime(seal_dir, roots=None):
    """Write the seal (OPERATOR, after an approved install). Returns the RuntimeSeal; its hash is for the owner to
    record outside the store."""
    if seal_dir is None:
        raise ContractError('seal.no_trusted_root', 'seal_dir')
    seal = RuntimeSeal(sys.version.split()[0], observe(roots or interpreter_roots()))
    path = Path(seal_dir) / SEAL_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(seal.to_json(), encoding='ascii')
    os.replace(tmp, path)
    return seal


class RuntimeSealChecker:
    """The real checker (TD-017 item 3): no setting turns it off."""

    def __init__(self, seal_dir, roots=None):
        self._dir, self._roots = seal_dir, roots

    def _load(self):
        if self._dir is None:
            return None
        path = Path(self._dir) / SEAL_FILE
        try:
            return RuntimeSeal.from_json(path.read_text(encoding='ascii'))
        except (OSError, ValueError):
            return None

    def seal_hash(self):
        seal = self._load()
        return seal.seal_hash if seal is not None else None

    def check(self):
        seal = self._load()
        if seal is None:
            return SealCheck(UNSEALED)
        return compare(seal, observe(self._roots or interpreter_roots()))


class PassingSealChecker:
    """Test double used with UNSEALED_FOR_TESTS compositions: always intact, no seal hash."""

    def check(self):
        return SealCheck(None)

    def seal_hash(self):
        return None


def make_checker(runtime_seal, seal_dir):
    """Composition helper (R3): the real checker unless the caller passed UNSEALED_FOR_TESTS or a checker."""
    if runtime_seal is UNSEALED_FOR_TESTS:
        return PassingSealChecker()
    if runtime_seal is None:
        return RuntimeSealChecker(seal_dir)
    return runtime_seal
