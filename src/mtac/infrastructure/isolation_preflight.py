"""Product isolation preflight (WP-P04-00, G03 constraint C-1 / C-2).

Before MTAC launches a provider process on the product roots, it proves, from the operator side and fail closed,
that the Codex sandbox identity cannot read MTAC's trusted state:

1. the roots name a `trusted_root` (one folder holding config, data, cache, logs and temp) that exists;
2. icacls shows an inheritable `CodexSandboxUsers` Deny(R) on it (`sandbox_read_denied`). MTAC never sets this ACE:
   the owner applies it (or delegates it), as for `p03-trusted` under MAC-APP-017;
3. a zero-quota `codex sandbox` probe (no model call) reads a control file in a fresh folder under the workspace
   root and is refused (`UnauthorizedAccessException`) on a canary file inside the trusted root.

Only all three give OK. Anything else (missing folder, no ACE, icacls failing, probe READABLE or INCONCLUSIVE, an
error while preparing the probe) is a problem, and `require()` raises before any spawn. The check runs again before
every provider start, because the ACE's durability across Codex upgrades is untested (C-2). The canary holds a random
token only; both probe files are removed afterwards.
"""
import secrets
import shutil
from dataclasses import dataclass

from mtac.infrastructure.sandbox_probe import ProbeResult, probe_sandbox_read, sandbox_read_denied
from mtac.ports.messages import ContractError

PROBE_DIR_NAME = '.mtac-preflight'


@dataclass(frozen=True)
class PreflightResult:
    ok: bool
    problems: tuple
    probe: ProbeResult = None


class SandboxIsolationPreflight:
    """`paths` is the PathManager; `codex_exe` the native Codex executable. `acl_check` and `probe` are injected for
    tests (defaults: the real icacls read and `codex sandbox` probe)."""

    def __init__(self, paths, codex_exe, acl_check=sandbox_read_denied, probe=probe_sandbox_read,
                 new_token=lambda: secrets.token_hex(8)):
        self._paths, self._exe = paths, codex_exe
        self._acl_check, self._probe, self._token = acl_check, probe, new_token

    def check(self):
        trusted = self._paths.trusted_root()
        if trusted is None:
            return PreflightResult(False, ('trusted_root_not_configured',))
        if not trusted.is_dir():
            return PreflightResult(False, ('trusted_root_missing',))
        try:
            denied = bool(self._acl_check(trusted))
        except Exception:                                       # noqa: BLE001 - any failure is "not proven"
            denied = False
        if not denied:
            return PreflightResult(False, ('trusted_root_not_read_denied',))
        token = self._token()
        work = probe_dir = canary = None
        try:
            probe_dir = self._paths.validate_path(self._paths.workspace_root() / PROBE_DIR_NAME / token,
                                                  self._paths.workspace_root())
            canary_dir = self._paths.validate_path(self._paths.temp_dir() / 'preflight', trusted)
            probe_dir.mkdir(parents=True, exist_ok=False)
            work = probe_dir
            canary_dir.mkdir(parents=True, exist_ok=True)
            control = probe_dir / 'control.txt'
            canary = canary_dir / ('canary-%s.txt' % token)
            control.write_text('control', encoding='ascii')
            canary.write_text(token, encoding='ascii')
            result = self._probe(self._exe, self._paths.codex_home(), probe_dir, control, canary)
        except Exception as exc:                                # noqa: BLE001 - fail closed, reason recorded
            return PreflightResult(False, ('probe_setup_failed:' + type(exc).__name__,))
        finally:
            if canary is not None:
                canary.unlink(missing_ok=True)
            if work is not None:
                shutil.rmtree(work, ignore_errors=True)
        if result.verdict != 'ISOLATED':
            return PreflightResult(False, ('sandbox_probe_' + result.verdict.lower(),), result)
        return PreflightResult(True, (), result)

    def require(self):
        """Raise ContractError('isolation_preflight.<first problem>') unless isolation is proven now."""
        r = self.check()
        if not r.ok:
            raise ContractError('isolation_preflight.' + r.problems[0].split(':')[0], 'sandbox')
        return r
