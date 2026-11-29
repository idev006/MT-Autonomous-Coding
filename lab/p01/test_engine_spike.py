import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from engine_spike import Gateway, MockProvider, Request, Result, run_probe


class Slow(MockProvider):
    async def execute(self, request):
        await asyncio.sleep(10)


class Wrong(MockProvider):
    async def execute(self, request):
        return Result('other', 'bad')


class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def test_mock(self):
        g = Gateway(MockProvider())
        result = await g.execute(Request('1','text','hello'))
        self.assertEqual(result.output, 'synthetic:hello')
        self.assertEqual(result.usage, 'UNKNOWN')
        self.assertEqual(g.state, 'READY')

    async def test_unsupported(self):
        with self.assertRaises(ValueError):
            await Gateway(MockProvider()).execute(Request('1','vision','x'))

    async def test_unknown(self):
        with self.assertRaises(ValueError):
            await Gateway(MockProvider()).execute(Request('1','embedding','x'))

    async def test_invalid_request(self):
        with self.assertRaises(ValueError):
            await Gateway(MockProvider()).execute(Request('','text','x'))

    async def test_wrong_result(self):
        g = Gateway(Wrong())
        with self.assertRaises(ValueError):
            await g.execute(Request('1','text','x'))
        self.assertEqual(g.state,'READY')

    async def test_timeout(self):
        g = Gateway(Slow())
        with self.assertRaises(TimeoutError):
            await g.execute(Request('1','text','x'), .02)
        self.assertEqual(g.state,'READY')

    async def test_cancel(self):
        g = Gateway(Slow())
        task = asyncio.create_task(g.execute(Request('1','text','x')))
        await asyncio.sleep(.01)
        with self.assertRaises(RuntimeError):
            await g.execute(Request('2','text','x'))
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(g.state,'READY')

    async def test_shutdown(self):
        g = Gateway(MockProvider()); g.shutdown()
        with self.assertRaises(RuntimeError):
            await g.execute(Request('1','text','x'))


@unittest.skipUnless(os.name=='posix','POSIX probe')
class ProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_exit_code(self):
        self.assertEqual(await run_probe([sys.executable,'-c','raise SystemExit(7)'], 2),7)

    async def test_timeout(self):
        with self.assertRaises(TimeoutError):
            await run_probe([sys.executable,'-c','import time; time.sleep(10)'], .2)

    async def test_cancel_group(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'child_done'
            started = Path(d)/'child_started'
            child = f'import time; from pathlib import Path; Path({str(started)!r}).touch(); time.sleep(3); Path({str(p)!r}).touch()'
            parent = f'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(10)'
            task = asyncio.create_task(run_probe([sys.executable,'-c',parent], 15))
            try:
                async with asyncio.timeout(8):
                    while not started.exists():
                        await asyncio.sleep(.02)
                self.assertFalse(p.exists())
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            await asyncio.sleep(3.2)
            self.assertFalse(p.exists())
