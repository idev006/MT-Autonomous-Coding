"""TreeHasherPort: observe a protected tree as {relative POSIX path: sha256} (SEC-07). Implementations must refuse
anything they cannot read safely (reparse points/junctions, paths escaping the root) with ContractError, so an
unreadable tree is reported as a violation rather than silently skipped."""
from typing import Protocol, runtime_checkable


@runtime_checkable
class TreeHasherPort(Protocol):
    def snapshot(self, root, base) -> dict:
        """Hash every regular file under `root` (which must lie inside the PathManager root `base`)."""
