import asyncio
import os
import socket
import tempfile
import unittest
from pathlib import Path
from poc import Journal
from ipc_spike import Probe, encode, receive


@unittest.skipUnless(hasattr(socket, 'SO_PEERCRED'), 'Linux only')
class IPCProbeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.journal = Journal(Path(self.temp.name) / 'journal.db')
        self.journal.start('demo')
        self.probe = Probe(self.temp.name, self.journal)
        await self.probe.start()
        self.writers = []

    async def asyncTearDown(self):
        for w in self.writers:
            w.close()
            await w.wait_closed()
        await self.probe.close()
        self.journal.close()
        self.temp.cleanup()

    async def connect(self, request=None):
        r, w = await asyncio.open_unix_connection(self.probe.path)
        self.writers.append(w)
        w.write(encode(request or {'topic': 'subscribe', 'project': 'demo'}))
        await w.drain()
        return r, w

    async def test_push_without_query(self):
        r, _ = await self.connect()
        self.assertEqual((await receive(r))['seq'], 0)
        self.probe.change('a', 0, 'RUNNING')
        self.assertEqual((await receive(r))['state'], 'RUNNING')

    async def test_two_subscribers(self):
        a, _ = await self.connect()
        b, _ = await self.connect()
        await receive(a); await receive(b)
        self.probe.change('a', 0, 'RUNNING')
        self.assertEqual(await receive(a), await receive(b))

    async def test_cross_project_denied(self):
        r, _ = await self.connect({'topic': 'subscribe', 'project': 'other'})
        self.assertEqual(await receive(r), {'error': 'DENIED'})

    async def test_forged_gate_denied(self):
        r, _ = await self.connect({'topic': 'gate.passed', 'project': 'demo'})
        self.assertEqual(await receive(r), {'error': 'DENIED'})
        self.assertEqual(self.journal.snapshot('demo')[1], 0)

    async def test_snapshot_reconnect(self):
        r, w = await self.connect()
        await receive(r)
        w.close(); await w.wait_closed()
        self.probe.change('a', 0, 'RUNNING')
        r2, _ = await self.connect()
        self.assertEqual((await receive(r2))['seq'], 1)
        self.probe.change('b', 1, 'DONE')
        self.assertEqual((await receive(r2))['seq'], 2)

    async def test_socket_permissions(self):
        self.assertEqual(os.stat(self.probe.path).st_mode & 0o777, 0o600)

    async def test_burst_no_gaps(self):
        r, _ = await self.connect()
        await receive(r)
        for i in range(125):
            self.probe.change(str(i), i, 'RUNNING')
        self.assertEqual([(await receive(r))['seq'] for _ in range(125)], list(range(1,126)))

    async def test_oversize_rejected(self):
        r, w = await asyncio.open_unix_connection(self.probe.path)
        self.writers.append(w)
        w.write(b'\xff\xff\xff\xff'); await w.drain()
        self.assertEqual(await asyncio.wait_for(r.read(), 2), b'')

    async def test_idle_disconnect_releases_slot(self):
        r, w = await self.connect()
        await receive(r)
        w.close(); await w.wait_closed()
        async with asyncio.timeout(2):
            while self.probe.clients:
                await asyncio.sleep(.02)
        self.assertEqual(len(self.probe.clients), 0)
