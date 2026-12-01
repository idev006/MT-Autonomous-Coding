"""ProcessRunnerPort (blueprint §8; MAC-007 EXEC-01): start a supervised process tree and stream its output.

Implementations must contain the whole tree (Windows Job Object; real runner in WP-P03-08), pass only the given
environment (no inheritance), never use a shell, and make `terminate()` kill every process of the tree and confirm
it. Tests use a scripted fake with the same interface.
"""
from typing import Protocol, runtime_checkable


@runtime_checkable
class ProcessHandle(Protocol):
    def read(self, timeout_s: float):
        """Next ('stdout' | 'stderr', line) within timeout, None if nothing arrived, or ('eof', None) at the end."""

    def terminate(self) -> bool:
        """Kill the whole process tree; True when no process of the tree is left alive."""

    def wait(self, timeout_s: float):
        """Exit code, or None if still running after timeout."""

    def close(self) -> None:
        """Release OS resources; anything still alive in the tree is killed. Safe to call twice."""


@runtime_checkable
class ProcessRunnerPort(Protocol):
    def start(self, argv: tuple, env: dict, cwd) -> ProcessHandle: ...
