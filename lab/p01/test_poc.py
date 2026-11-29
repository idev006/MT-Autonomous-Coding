import json
import struct
import unittest
import tempfile
from pathlib import Path
from poc import Journal, TransientBuffer, decode_frame, MAX_FRAME


def frame(raw):
    return struct.pack('>I',len(raw))+raw

class FrameTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(decode_frame(frame(b'{"x":1}')),{'x':1})
    def test_invalid(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e999}', b'[]', b'\xff', b'{"x":'+b'['*34+b'0'+b']'*34+b'}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError): decode_frame(frame(raw))
    def test_lengths(self):
        for raw in (b'',struct.pack('>I',0),struct.pack('>I',MAX_FRAME+1),frame(b'{}')[:-1]):
            with self.subTest(raw=raw), self.assertRaises(ValueError): decode_frame(raw)

class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'test.db'; self.j=Journal(self.path); self.j.start('a')
    def tearDown(self):
        self.j.close(); self.tmp.cleanup()
    def test_commit_replay(self):
        e,s,_=self.j.snapshot('a'); self.j.change('a','k',s,'RUNNING'); self.assertEqual(self.j.snapshot('a')[1:],(1,'RUNNING')); self.assertEqual(self.j.replay('a',e,0)[0][2],'RUNNING')
    def test_rollback(self):
        e,s,_=self.j.snapshot('a');
        with self.assertRaises(RuntimeError): self.j.change('a','k',s,'RUNNING',fail=True)
        self.assertEqual(self.j.snapshot('a')[1:],(0,'READY')); self.assertEqual(self.j.replay('a',e,0),[]); self.assertEqual(self.j.change('a','k',0,'RUNNING'),1)
    def test_duplicate_and_conflict(self):
        self.assertEqual(self.j.change('a','k',0,'RUNNING'),self.j.change('a','k',0,'RUNNING'))
        with self.assertRaises(ValueError): self.j.change('a','k',0,'OTHER')
        with self.assertRaises(ValueError): self.j.change('a','new',0,'OTHER')
        self.assertEqual(self.j.snapshot('a')[1],1)
    def test_restart(self):
        e,_,_=self.j.snapshot('a'); self.j.change('a','k',0,'RUNNING'); self.j.close(); self.j=Journal(self.path); self.assertEqual(self.j.replay('a',e,0)[0][0],1)
    def test_paged_replay(self):
        e,_,_=self.j.snapshot('a');
        for i in range(105): self.j.change('a',str(i),i,str(i))
        first=self.j.replay('a',e,0); second=self.j.replay('a',e,first[-1][0]); self.assertEqual([x[0] for x in first+second],list(range(1,106)))
    def test_invalid_cursor(self):
        e,_,_=self.j.snapshot('a');
        for ep,seq in [('bad',0),(e,1),(e,-1)]:
            with self.assertRaises(ValueError): self.j.replay('a',ep,seq)
    def test_project_partition(self):
        self.j.start('b'); self.j.change('a','k',0,'RUNNING'); self.assertEqual(self.j.replay('b',self.j.snapshot('b')[0],0),[])

class BufferTests(unittest.TestCase):
    def test_count_limit(self):
        b=TransientBuffer(3,1000)
        for _ in range(100): b.push(b'x')
        self.assertEqual((len(b.items),b.size,b.dropped),(3,3,97))
    def test_byte_limit(self):
        b=TransientBuffer(100,10)
        for _ in range(20): b.push(b'1234')
        b.push(b'x'*11); self.assertEqual((len(b.items),b.size,b.dropped),(2,8,19))

if __name__=='__main__': unittest.main()
