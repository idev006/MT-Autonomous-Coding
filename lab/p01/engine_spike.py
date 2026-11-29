"""Offline feasibility only. Not an OS sandbox or live provider."""
import asyncio
import os
import signal
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class Capability(Enum):
    SUPPORTED = 'supported'
    UNSUPPORTED = 'unsupported'
    UNKNOWN = 'unknown'


@dataclass(frozen=True)
class Request:
    task_id: str
    capability: str
    prompt: str


@dataclass(frozen=True)
class Result:
    task_id: str
    output: str
    usage: str = 'UNKNOWN'


class Provider(Protocol):
    def capability(self, name: str) -> Capability: ...
    async def execute(self, request: Request) -> Result: ...


class MockProvider:
    def capability(self, name):
        return {'text': Capability.SUPPORTED, 'vision': Capability.UNSUPPORTED}.get(name, Capability.UNKNOWN)

    async def execute(self, request):
        await asyncio.sleep(0)
        return Result(request.task_id, 'synthetic:' + request.prompt)


class Gateway:
    def __init__(self, provider: Provider):
        self.provider = provider
        self.state = 'READY'

    async def execute(self, request: Request, timeout: float = 1):
        if self.state != 'READY':
            raise RuntimeError('busy')
        if not request.task_id or not request.prompt or timeout <= 0:
            raise ValueError('invalid request')
        if self.provider.capability(request.capability) is not Capability.SUPPORTED:
            raise ValueError('capability unavailable')
        self.state = 'RUNNING'
        try:
            result = await asyncio.wait_for(self.provider.execute(request), timeout)
            if not isinstance(result, Result) or result.task_id != request.task_id:
                raise ValueError('invalid result')
            return result
        finally:
            self.state = 'READY'

    def shutdown(self):
        if self.state != 'READY':
            raise RuntimeError('busy')
        self.state = 'STOPPED'


async def run_probe(argv, timeout):
    """POSIX process-group timeout probe, not a security boundary."""
    if os.name != 'posix':
        raise NotImplementedError('POSIX only')
    proc = await asyncio.create_subprocess_exec(*argv, start_new_session=True,
                                               stdout=asyncio.subprocess.DEVNULL,
                                               stderr=asyncio.subprocess.DEVNULL)
    try:
        return await asyncio.wait_for(proc.wait(), timeout)
    except (TimeoutError, asyncio.CancelledError):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()
        raise
