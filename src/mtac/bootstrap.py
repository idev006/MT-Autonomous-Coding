"""Composition root (WP-P02-04 seed): the one place that wires platform managers in a fixed order.

1. bootstrap roots from the Windows known folder (no configuration read yet, §4.2);
2. ConfigManager reads the one settings file from PathManager.config_dir() (§4.3);
3. the effective PathManager is rebuilt from validated settings (paths.workspace_root).
Everything returned is immutable; callers receive the managers by injection, never look them up.

`build_core` (WP-P03-04) wires the trusted core on top: the SQLite store at PathManager.database_path(), the topic
registry, CoreFacade, the Governor and the IntegrityGuard (filesystem tree hasher through PathManager), with the
real clock and UUID source; run.start checks the frozen contract against the configuration as it is now. Trusted core identities are scoped to
the projects registered in the store when the core is built.
"""
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from mtac.communication.topics import core_registry
from mtac.core.facade import CoreFacade
from mtac.core.governor import Governor
from mtac.core.integrity import IntegrityGuard
from mtac.infrastructure.sqlite_store import SQLiteStore
from mtac.infrastructure.tree_hasher import FsTreeHasher
from mtac.platform import winfolders
from mtac.platform.config import ConfigManager, Snapshot
from mtac.platform.paths import PathManager, Roots, default_roots
from mtac.ports.messages import Caller, Role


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


@dataclass(frozen=True)
class Core:
    facade: CoreFacade
    governor: Governor
    integrity: IntegrityGuard
    store: SQLiteStore
    registry: object
    projects: frozenset = frozenset()
    owner_sid: str = None


OWNER_ROLES = frozenset({Role.OPERATOR, Role.APPROVER, Role.SCOPED_READER})


def local_caller(core, sid):
    """Identity boundary for local clients (CLI now, IPC later): the OS account of the calling process.
    The account that owns the store is the owner console; any other account (e.g. the ADR-007 `mtac-agent`
    sandbox identity) is an untrusted AGENT and is denied by every authorization check."""
    if sid == core.owner_sid:
        return Caller('sid:' + sid, OWNER_ROLES, core.projects)
    return Caller('sid:' + sid, frozenset({Role.AGENT}), frozenset())


def utc_now():
    return datetime.now(timezone.utc)


def new_uuid():
    return str(uuid.uuid4())


def open_cli_session():
    """CLI session for this process: (ApplicationPort, Caller from the process SID, id source, close)."""
    core = build_core(build_platform())
    return core.facade, local_caller(core, winfolders.current_user_sid()), new_uuid, core.store.close


def build_core(platform: Platform, clock=utc_now, new_id=new_uuid, owner_sid=None) -> Core:
    """Open (or create) the trusted store and wire the core. The caller owns `core.store.close()`.
    `owner_sid` (the current process's SID by default) claims store ownership on first use."""
    db = platform.paths.validate_path(platform.paths.database_path(), platform.paths.data_dir())
    db.parent.mkdir(parents=True, exist_ok=True)
    platform.paths.validate_path(db, platform.paths.data_dir())      # re-check after creating the folder
    store = SQLiteStore(db)
    try:
        projects = frozenset(store.project_ids())
        state = Caller('core.state', frozenset({Role.STATE_MANAGER}), projects)
        governor_id = Caller('core.governor', frozenset({Role.POLICY_GOVERNOR}), projects)
        security_id = Caller('core.security', frozenset({Role.SECURITY_GOVERNOR}), projects)
        registry = core_registry()
        # the frozen contract must match the configuration as it is *now* (re-read, not the boot snapshot)
        facade = CoreFacade(registry, store, clock, new_id, state, lambda: platform.config.load().hash)
        owner = store.claim_owner(owner_sid or winfolders.current_user_sid())
        return Core(facade, Governor(facade, store, clock, governor_id),
                    IntegrityGuard(facade, store, FsTreeHasher(platform.paths), security_id), store, registry,
                    projects, owner)
    except BaseException:
        store.close()
        raise
