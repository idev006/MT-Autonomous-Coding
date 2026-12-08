"""Claude CLI detection (CR-001 WP-P05A-01, MAC-APP-021): find the installed CLI, read its version and judge it
against the pinned supported range. There is no adapter here yet (WP-P05A-04); nothing in this module starts a
session, signs in, installs, downloads or calls a model.

- Supported range: `SUPPORTED_CLI` holds major.minor pins, like the Codex adapter. The owner pinned `2.1` after the
  version probe on the target host (CR-001 open point 2, MAC-APP-025). Another major.minor is UNSUPPORTED until a new
  owner decision; an empty pin set means UNPINNED, which is not supported: a provider is never registered on a guess.
- Version text: the CLI prints e.g. `2.1.211 (Claude Code)` (Claude Code setup docs). Any other shape is UNREADABLE,
  never parsed by guess.
- Probe environment: the version probe runs with the allowlisted child environment plus the documented switches
  that turn off auto-update, telemetry, error reporting and other non-essential traffic.
- Credential variables: an API key or token in MTAC's environment would make the CLI bill the API instead of the
  owner's subscription (Claude Code authentication docs). Only the NAMES that are set are reported, never a value;
  the child environment allowlist never passes them on (paths.child_environment).
"""
import re
from dataclasses import dataclass
from enum import Enum

PROVIDER_ID = 'claude-cli'
SUPPORTED_CLI = frozenset({'2.1'})      # owner pin after the probe (CR-001 open point 2, MAC-APP-025)
VERSION = re.compile(r'^(\d+)\.(\d+)\.(\d+) \(Claude Code\)$')
PROBE_ENV = {'DISABLE_AUTOUPDATER': '1', 'DISABLE_TELEMETRY': '1', 'DISABLE_ERROR_REPORTING': '1',
             'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1'}
CREDENTIAL_ENV = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN')


class InstallStatus(Enum):
    MISSING = 'MISSING'                 # no native executable found
    UNREADABLE = 'UNREADABLE'           # the version probe gave no recognisable version
    UNPINNED = 'UNPINNED'               # readable, but the owner has not pinned any supported range yet
    UNSUPPORTED = 'UNSUPPORTED'         # readable, outside the pinned range
    SUPPORTED = 'SUPPORTED'


@dataclass(frozen=True)
class ClaudeInstall:
    status: InstallStatus
    version: str = None                 # 'major.minor.patch' when readable

    @property
    def supported(self):
        return self.status is InstallStatus.SUPPORTED


def parse_version(text):
    """'major.minor.patch' from the first line of `claude --version`, or None if the text has another shape."""
    first = (text or '').strip().splitlines()
    m = VERSION.match(first[0].strip()) if first else None
    return '%s.%s.%s' % m.group(1, 2, 3) if m else None


def assess(found, version_text, supported=None):
    """Judge one installation. `found` is whether a native executable exists; `version_text` is the probe output;
    `supported` defaults to the pinned SUPPORTED_CLI, read at call time."""
    supported = SUPPORTED_CLI if supported is None else supported
    if not found:
        return ClaudeInstall(InstallStatus.MISSING)
    version = parse_version(version_text)
    if version is None:
        return ClaudeInstall(InstallStatus.UNREADABLE)
    if not supported:
        return ClaudeInstall(InstallStatus.UNPINNED, version)
    major_minor = version.rsplit('.', 1)[0]
    return ClaudeInstall(InstallStatus.SUPPORTED if major_minor in supported else InstallStatus.UNSUPPORTED, version)


def credential_variables(environ):
    """Sorted names of credential variables that are set (non-empty) in `environ`. Values are never read out."""
    upper = {k.upper(): k for k in environ}
    return tuple(sorted(name for name in CREDENTIAL_ENV if name in upper and environ[upper[name]]))
