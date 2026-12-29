"""Composition root (WP-P02-04 seed): the one place that wires platform managers in a fixed order.

1. bootstrap roots from the Windows known folder (no configuration read yet, §4.2);
2. ConfigManager reads the one settings file from PathManager.config_dir() (§4.3);
3. the effective PathManager is rebuilt from validated settings (paths.workspace_root).
Everything returned is immutable; callers receive the managers by injection, never look them up.

`build_core` (WP-P03-04) wires the trusted core on top: the SQLite store at PathManager.database_path(), the topic
registry, CoreFacade, the Governor and the IntegrityGuard (filesystem tree hasher through PathManager), with the
real clock and UUID source (`build_verification` adds the trusted verifier, WP-P03-09); run.start checks the frozen contract against the configuration as it is now. Trusted core identities are scoped to
the projects registered in the store when the core is built.
"""
import os
import secrets
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from mtac.communication.topics import core_registry
from mtac.core.engine_host import EngineHost
from mtac.core.audit import SecurityAudit
from mtac.core.facade import CoreFacade
from mtac.core.governor import Governor
from mtac.core.integrity import IntegrityGuard
from mtac.core.attempt import AttemptRunner
from mtac.core.gateway import AIGateway
from mtac.core.lesson_service import LessonService
from mtac.core.research_workflow import ResearchWorkflow
from mtac.core.verifier import TrustedVerifier
from mtac.infrastructure.git_candidates import GitCandidates
from mtac.infrastructure.isolation_preflight import SandboxIsolationPreflight
from mtac.infrastructure.job_runner import JobObjectRunner
from mtac.infrastructure.runtime_seal import make_checker, seal_runtime
from mtac.infrastructure.oracle_runner import ProtectedOracleRunner
from mtac.infrastructure.lesson_store import SQLiteLessonStore
from mtac.infrastructure.research_store import SQLiteResearchStore
from mtac.infrastructure.scoped_memory import SQLiteMemoryStore
from mtac.engines import registry as engine_registry
from mtac.infrastructure.runtime_store import SQLiteRuntimeStore
from mtac.infrastructure.sqlite_store import SQLiteStore
from mtac.infrastructure.tree_hasher import FsTreeHasher
from mtac.infrastructure.workflow_store import SQLiteWorkflowStore
from mtac.platform import winfolders
from mtac.platform.config import ConfigManager, Snapshot
from mtac.platform.paths import (PathManager, Roots, child_environment, claude_executable, default_roots, find_tool,
                                 native_tool, trusted_interpreter)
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
    audit: SecurityAudit = None
    seal: object = None              # runtime seal checker (TD-017): real, or the R3 test double

    def close(self):
        """Write pending and suppressed audit entries (TD-014), then close the store."""
        try:
            if self.audit is not None:
                self.audit.close()
        finally:
            self.store.close()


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
    return core.facade, local_caller(core, winfolders.current_user_sid()), new_uuid, core.close


def runtime_seal_command(platform: Platform = None, sid=None):
    """`mtac runtime seal` (TD-017 item 1): the store owner (OPERATOR) seals the active runtime after an approved
    install. Returns (seal hash, file count); the owner records the hash outside the store."""
    from mtac.ports.messages import ContractError
    platform = platform or build_platform()
    core = build_core(platform)
    try:
        caller = local_caller(core, sid or winfolders.current_user_sid())
        if not caller.has(Role.OPERATOR):
            raise ContractError('auth_denied', 'caller')
        seal = seal_runtime(platform.paths.trusted_root())
    finally:
        core.close()
    return seal.seal_hash, len(seal.entries)


def export_path_check(path, platform: Platform = None):
    """R9 / TD-015 item 5: an evidence export goes to a NEW file outside the trusted root, the data and workspace
    roots and the application directory. Returns None, or a refusal reason."""
    platform = platform or build_platform()
    if str(path).startswith(('\\\\', '//')):                # UNC or device path: local files only (review MINOR)
        return 'out_not_local'
    p = Path(os.path.abspath(path))
    if p.exists():
        return 'out_exists'
    if not p.parent.is_dir():
        return 'out_parent_missing'
    real = Path(os.path.realpath(p.parent)) / p.name
    roots = (platform.paths.trusted_root(), platform.paths.data_dir(), platform.paths.workspace_root(),
             platform.paths.app_dir())
    for root in roots:
        if root is None:
            continue
        r = Path(os.path.realpath(root))
        if real == r or r in real.parents:
            return 'out_inside_mtac_root'
    return None


def build_core(platform: Platform, clock=utc_now, new_id=new_uuid, owner_sid=None, runtime_seal=None) -> Core:
    """Open (or create) the trusted store and wire the core. The caller owns `core.store.close()`.
    `owner_sid` (the current process's SID by default) claims store ownership on first use.
    `runtime_seal` (TD-017 R3): None = the real checker over the trusted root's seal; tests, the P06 proof and lab
    tools pass the R3 test seam of `infrastructure.runtime_seal` explicitly (product entry points never do)."""
    seal = make_checker(runtime_seal, platform.paths.trusted_root())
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
        memory, research = SQLiteMemoryStore(store), SQLiteResearchStore(store)
        # research workflow without a fetcher: live egress needs owner decision 2, and no replay fixture is
        # configured for the product, so `research.fetch` is not offered (WP-P04-07)
        workflow = ResearchWorkflow(research, SQLiteWorkflowStore(store), clock)
        lessons = LessonService(SQLiteLessonStore(store, memory), research, clock)
        audit = SecurityAudit(store, clock, new_id, platform.settings.security.audit_burst)        # TD-014
        facade = CoreFacade(registry, store, clock, new_id, state, lambda: platform.config.load().hash,
                            memory=memory, research=workflow, lessons=lessons,
                            runtime=SQLiteRuntimeStore(store),          # P06 run-time store (WP-P06-03/04)
                            audit=audit)
        owner = store.claim_owner(owner_sid or winfolders.current_user_sid())
        return Core(facade, Governor(facade, store, clock, governor_id, seal_hash=seal.seal_hash),
                    IntegrityGuard(facade, store, FsTreeHasher(platform.paths), security_id), store, registry,
                    projects, owner, audit, seal)
    except BaseException:
        store.close()
        raise


@dataclass(frozen=True)
class Execution:
    runner: JobObjectRunner
    candidates: object               # GitCandidates, or None when git is not installed
    gateway: AIGateway
    codex_version: str = None        # observed `codex --version`, or None when codex is not installed
    claude_version: str = None       # observed `claude --version`, or None when not probed (CR-001 WP-P05A-04)


def probe_version(runner, exe, env, cwd, timeout_s=30):
    """First stdout line of `<exe> --version`, run under a Job Object (local only: no login, no quota)."""
    handle = runner.start([str(exe), '--version'], env, cwd)
    try:
        end = utc_now().timestamp() + timeout_s
        while utc_now().timestamp() < end:
            item = handle.read(0.5)
            if item and item[0] == 'stdout' and item[1].strip():
                return item[1].strip()
            if item and item[0] == 'eof':
                return None
        return None
    finally:
        handle.terminate()
        handle.close()


def build_execution(platform: Platform, core: Core, clock=utc_now, codex_override=None) -> Execution:
    """Runner, Git candidates and the AI gateway. The Codex adapter is registered only when the installed CLI is a
    supported version; a missing or unsupported CLI means no provider (fail closed), never a different one.
    `codex_override` = (argv prefix, version text) replaces the installed CLI with a recorded-stream double for offline
    dry runs; the launch policy still checks every argument after the prefix. The installed CLI always gets the
    sandbox isolation preflight (WP-P04-00): no provider process starts unless the trusted root is read-denied to the
    sandbox and the zero-quota probe shows it."""
    from mtac.providers.codex_cli import CodexCliProvider
    from mtac.ports.messages import ContractError
    runner = JobObjectRunner()
    git = find_tool('git')
    candidates = GitCandidates(platform.paths, str(git), FsTreeHasher(platform.paths)) if git else None
    providers, version = {}, None
    codex = None if codex_override else native_tool('codex')   # never the npm .cmd shim (no shell)
    if codex_override:
        try:
            provider = CodexCliProvider(runner, platform.paths, codex_override[1], codex_exe=tuple(codex_override[0]))
            providers[provider.describe().provider_id] = provider
            version = codex_override[1]
        except ContractError:
            pass
    if codex:
        platform.paths.ensure_directories()
        version = probe_version(runner, codex, child_environment({'CODEX_HOME': str(platform.paths.codex_home())}),
                                platform.paths.temp_dir())
        try:
            preflight = SandboxIsolationPreflight(platform.paths, str(codex)).require    # C-1: before every spawn
            provider = CodexCliProvider(runner, platform.paths, version or '', codex_exe=str(codex),
                                        preflight=preflight)
            providers[provider.describe().provider_id] = provider
        except ContractError:
            pass                                        # unsupported version: registered nowhere
    claude_version = _register_claude(platform, runner, providers)
    gateway_id = Caller('core.gateway', frozenset({Role.GATEWAY}), core.projects)
    return Execution(runner, candidates, AIGateway(providers, core.facade, gateway_id, clock), version,
                     claude_version)


def _register_claude(platform, runner, providers):
    """CR-001 WP-P05A-04: the Claude CLI adapter (PROPOSAL mode only) is registered when the roots name an MTAC Claude
    home, the native claude.exe exists and its version is inside the owner's pin (MAC-APP-025). Anything else means no
    Claude provider, never a different one. The version probe is local (no sign-in, no model call)."""
    from mtac.providers import claude_cli
    from mtac.ports.messages import ContractError
    if platform.paths.roots.claude_home is None:
        return None
    exe = claude_executable()
    if exe is None:
        return None
    home = platform.paths.claude_home()
    platform.paths.ensure_directories()
    version = probe_version(runner, exe, child_environment(dict(claude_cli.PROBE_ENV, CLAUDE_CONFIG_DIR=str(home))),
                            platform.paths.temp_dir())
    try:
        provider = claude_cli.ClaudeCliProvider(runner, platform.paths, version or '', str(exe))
        providers[provider.describe().provider_id] = provider
    except ContractError:
        pass                                            # unsupported or unreadable version: registered nowhere
    return version


def new_nonce():
    return secrets.token_hex(16)


def build_verification(platform: Platform, core: Core, execution: Execution, nonce=new_nonce) -> TrustedVerifier:
    """Protected verification (WP-P03-09): the trusted verifier over the oracle runner. The collector runs on the
    interpreter that runs MTAC itself. Git is mandatory: without it there is no candidate to verify (fail closed)."""
    from mtac.ports.messages import ContractError
    if execution.candidates is None:
        raise ContractError('git_required', 'git')
    oracle = ProtectedOracleRunner(platform.paths, execution.runner, execution.candidates, trusted_interpreter())
    identity = Caller('core.verifier', frozenset({Role.TRUSTED_VERIFIER}), core.projects)
    return TrustedVerifier(core.facade, core.store, core.integrity, oracle, execution.candidates, identity, nonce,
                           seal=core.seal)


def build_attempt_runner(core: Core, execution: Execution, verifier: TrustedVerifier, clock=utc_now) -> AttemptRunner:
    """One brief-to-verified-candidate attempt (WP-P03-10): gateway, Git candidates and the trusted verifier."""
    identity = Caller('core.capture', frozenset({Role.TRUSTED_CAPTURE}), core.projects)
    return AttemptRunner(core.facade, core.store, execution.gateway, execution.candidates, verifier, identity, clock)


def build_engine_host(entries=None) -> EngineHost:
    """The engine section (TD-005 items 2 and 5): every engine in `mtac.engines.registry`, registered and started, with
    the role allowlist taken from the same list. The core calls engines only through `EngineHost.execute`."""
    entries = engine_registry.ENGINES if entries is None else entries
    host = EngineHost(role_operations=engine_registry.role_operations(entries))
    for e in entries:
        host.register(e.factory())
    host.start()
    return host


def build_scheduler(core: Core, execution: Execution, verifier: TrustedVerifier, oracle_root, oracle_base,
                    engines: EngineHost = None, clock=utc_now, notify=None, worker_id='core.scheduler'):
    """The P06 scheduler (WP-P06-07/09) over the real effects: the Engineering engine through `EngineHost.execute`
    with the gateway port bound by the core, Git candidates, and the trusted verifier with task or full scope.
    `worker_id` is the lease holder (TD-010): stable for a worker across restarts, distinct between workers."""
    from mtac.core.pipeline import Pipeline
    from mtac.core.scheduler import Scheduler
    if execution.candidates is None:
        from mtac.ports.messages import ContractError
        raise ContractError('git_required', 'git')
    engines = engines or build_engine_host()
    capture = Caller('core.capture', frozenset({Role.TRUSTED_CAPTURE}), core.projects)
    effects = Pipeline(core.facade, core.store, engines, execution.gateway, execution.candidates, verifier, capture,
                       clock, new_uuid, oracle_root, oracle_base)
    rng = secrets.SystemRandom()                         # TD-003 item 7: the injected random source for backoff
    return Scheduler(core.facade, core.store, SQLiteRuntimeStore(core.store), core.governor, effects, clock,
                     new_uuid, worker_id, jitter=lambda: 0.5 + rng.random() / 2, notify=notify,
                     security=Caller('core.security', frozenset({Role.SECURITY_GOVERNOR}), core.projects),
                     seal=core.seal)
