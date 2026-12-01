"""Protected verification port (WP-P03-09; blueprint §4.6 AES-005 QA-01, §8 SEC-07).

`stage` builds a fresh verification area in the TRUSTED data area (never the agent workspace):
- the exact candidate commit, exported from the trusted repository;
- a copy of the protected acceptance tree.
It returns the exact oracle bytes it copied, so the core can hash them against the approved manifest.

`run` executes the trusted collector over that area under a contained process tree with a deadline. It returns
only observations:
- the OS exit code;
- the report file bytes;
- a digest of the output.
The verdict is decided by the core (mtac.domain.verification), never by the adapter or the child process.
"""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol, runtime_checkable

from mtac.domain.common import HEX64, check_id
from mtac.ports.messages import ContractError


def _hex(value, kind):
    if not isinstance(value, str) or not HEX64.match(value):
        raise ContractError('invalid_hash', kind)


@dataclass(frozen=True)
class StagedSuite:
    project_id: str
    verification_id: str
    root: object                     # Path inside PathManager.verification_dir(...)
    candidate_dir: object
    oracle_dir: object
    report_path: object
    sources: object                  # {relative POSIX path: bytes} exactly as copied

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.verification_id, 'verification_id')
        if not isinstance(self.sources, (dict, MappingProxyType)) or \
                not all(isinstance(k, str) and isinstance(v, bytes) for k, v in self.sources.items()):
            raise ContractError('invalid_sources', 'sources')
        object.__setattr__(self, 'sources', MappingProxyType(dict(self.sources)))


@dataclass(frozen=True)
class OracleObservation:
    exit_code: object                # int, or None when the process never exited by itself
    timed_out: bool
    cancelled: bool
    report: object                   # bytes, or None when no report file exists
    output_sha256: str               # digest of every captured output line (stream-tagged), never parsed
    output_lines: int
    collector_sha256: str
    interpreter: str
    environment: object = None       # {interpreter, interpreter_sha256, python_version, platform, flags, env_names}
    environment_sha256: str = None

    def __post_init__(self):
        if self.exit_code is not None and type(self.exit_code) is not int:
            raise ContractError('invalid_exit_code', 'exit_code')
        if type(self.timed_out) is not bool or type(self.cancelled) is not bool:
            raise ContractError('invalid_flag', 'timed_out')
        if self.report is not None and not isinstance(self.report, bytes):
            raise ContractError('invalid_report', 'report')
        _hex(self.output_sha256, 'output_sha256')
        _hex(self.collector_sha256, 'collector_sha256')
        if not isinstance(self.environment, (dict, MappingProxyType)):
            raise ContractError('environment_required', 'environment')
        object.__setattr__(self, 'environment', MappingProxyType(dict(self.environment)))
        _hex(self.environment_sha256, 'environment_sha256')
        if type(self.output_lines) is not int or self.output_lines < 0:
            raise ContractError('invalid_count', 'output_lines')


@runtime_checkable
class OraclePort(Protocol):
    def stage(self, candidate, oracle_root, oracle_base, verification_id) -> StagedSuite: ...

    def run(self, staged, nonce, deadline_s, token) -> OracleObservation: ...
