"""Filesystem TreeHasher (SEC-07). Every directory and file is validated by PathManager against its root; reparse
points anywhere in the tree are refused (a junction could swap the protected content for something else); each file
is read through `PathManager.open_confined`, which re-checks the opened handle's final path (TOCTOU). Bounded: at
most `max_files` files and `max_bytes` in total."""
import hashlib
import os
from pathlib import Path

from mtac.domain.manifest import check_rel_path
from mtac.platform import winfolders
from mtac.platform.paths import PathError
from mtac.ports.messages import ContractError


class FsTreeHasher:
    def __init__(self, paths, max_files=10000, max_bytes=512 * 1024 * 1024):
        self._paths, self._max_files, self._max_bytes = paths, max_files, max_bytes

    def snapshot(self, root, base):
        root, base = Path(root), Path(base)
        try:
            self._paths.validate_path(root, base)
        except PathError as exc:
            raise ContractError('tree.' + exc.reason, 'root') from None
        if not root.is_dir():
            raise ContractError('tree.not_a_directory', 'root')
        out, total = {}, 0
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            for name in sorted(dirnames) + sorted(filenames):
                p = Path(dirpath) / name
                if p.is_symlink() or winfolders.is_reparse_point(p):
                    raise ContractError('tree.reparse_point', 'root')
            dirnames.sort()
            for name in sorted(filenames):
                p = Path(dirpath) / name
                rel = p.relative_to(root).as_posix()
                try:
                    check_rel_path(rel)
                except ValueError:
                    raise ContractError('tree.invalid_name', 'root') from None
                if len(out) >= self._max_files:
                    raise ContractError('tree.too_many_files', 'root')
                h = hashlib.sha256()
                try:
                    with self._paths.open_confined(p, base) as f:
                        for chunk in iter(lambda: f.read(1 << 20), b''):
                            total += len(chunk)
                            if total > self._max_bytes:
                                raise ContractError('tree.too_large', 'root')
                            h.update(chunk)
                except PathError as exc:
                    raise ContractError('tree.' + exc.reason, 'root') from None
                except OSError:
                    raise ContractError('tree.unreadable', 'root') from None
                out[rel] = h.hexdigest()
        return out
