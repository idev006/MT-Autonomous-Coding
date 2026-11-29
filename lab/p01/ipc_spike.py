"""Linux-only synthetic IPC/replay feasibility; not production isolation."""
import asyncio
import json
import os
import socket
import struct
from pathlib import Path
from poc import Journal, MAX_FRAME, decode_frame


def encode(obj):
    data = json.dumps(obj, allow_nan=False, separators=(',', ':')).encode()
    if not 0 < len(data) <= MAX_FRAME:
        raise ValueError('frame size')
    return struct.pack('>I', len(data)) + data


async def receive(reader, timeout=2):
    async with asyncio.timeout(timeout):
        header = await reader.readexactly(4)
        n, = struct.unpack('>I', header)
        if not 0 < n <= MAX_FRAME:
            raise ValueError('frame size')
        return decode_frame(header + await reader.readexactly(n))


class Probe:
    """Single-project, same-UID Linux socket probe; no claim of agent containment."""
    def __init__(self, directory, journal):
        self.directory = Path(directory)
        self.path = self.directory / 'probe.sock'
        self.journal = journal
        self.changed = asyncio.Event()
        self.server = None
        self.clients = set()
        self.closing = False

    async def start(self):
        if not hasattr(socket, 'SO_PEERCRED'):
            raise NotImplementedError('Linux peer credentials required')
        if self.directory.stat().st_mode & 0o077:
            raise ValueError('private directory required')
        self.server = await asyncio.start_unix_server(self.handle, path=self.path)
        self.path.chmod(0o600)

    def change(self, key, revision, state):
        seq = self.journal.change('demo', key, revision, state)
        self.changed.set()
        return seq

    async def send(self, writer, obj):
        writer.write(encode(obj))
        await asyncio.wait_for(writer.drain(), 2)

    async def handle(self, reader, writer):
        task = asyncio.current_task()
        if len(self.clients) >= 4:
            writer.close()
            return
        self.clients.add(task)
        try:
            sock = writer.get_extra_info('socket')
            _, uid, _ = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid != os.getuid():
                return
            request = await receive(reader)
            if set(request) != {'topic', 'project'} or request != {'topic': 'subscribe', 'project': 'demo'}:
                await self.send(writer, {'error': 'DENIED'})
                return
            epoch, cursor, state = self.journal.snapshot('demo')
            await self.send(writer, {'kind': 'snapshot', 'epoch': epoch, 'seq': cursor, 'state': state})
            while not self.closing and not reader.at_eof():
                self.changed.clear()
                rows = self.journal.replay('demo', epoch, cursor)
                for seq, event_id, state in rows:
                    await self.send(writer, {'kind': 'event', 'seq': seq, 'id': event_id, 'state': state})
                    cursor = seq
                if not rows:
                    try:
                        await asyncio.wait_for(self.changed.wait(), .05)
                    except TimeoutError:
                        pass  # journal catch-up, not client polling
        except (ValueError, OSError, EOFError, TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
            self.clients.discard(task)

    async def close(self):
        self.closing = True
        self.changed.set()
        self.server.close()
        tasks = list(self.clients)
        for task in tasks:
            task.cancel()
        await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 4)
        await self.server.wait_closed()
        self.path.unlink(missing_ok=True)
