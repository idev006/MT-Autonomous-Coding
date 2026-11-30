"""Composition root (WP-P02-04 seed): the one place that wires platform managers in a fixed order.

1. bootstrap roots from the Windows known folder (no configuration read yet, §4.2);
2. ConfigManager reads the one settings file from PathManager.config_dir() (§4.3);
3. the effective PathManager is rebuilt from validated settings (paths.workspace_root).
Everything returned is immutable; callers receive the managers by injection, never look them up.
"""
from dataclasses import dataclass, replace
from pathlib import Path

from mtac.platform.config import ConfigManager, Snapshot
from mtac.platform.paths import PathManager, Roots, default_roots


@dataclass(frozen=True)
class Platform:
    paths: PathManager
    config: ConfigManager
    settings: Snapshot


def build_platform(roots: Roots = None) -> Platform:
    roots = roots or default_roots()
    bootstrap_paths = PathManager(roots)
    config = ConfigManager(bootstrap_paths)
    settings = config.load()
    workspace = settings.paths.workspace_root
    if workspace:
        roots = replace(roots, workspace_root=Path(workspace))
    paths = PathManager(roots)                       # config_dir is unchanged, so config stays valid
    return Platform(paths=paths, config=ConfigManager(paths), settings=settings)
