import gate
import sqlite3
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory

class Gate(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(gate,'FUNCTION','f'*20))
        p=Path(self.enterContext(TemporaryDirectory()))/'export.db'
        db=sqlite3.connect(p)
        db.executescript('CREATE TABLE links(id INTEGER PRIMARY KEY);INSERT INTO links VALUES (1);')
        db.close()
        self.a=SimpleNamespace(old='a'*20,new='b'*20,sha='c'*40,backup=p,promote='b'*20,single_writer=True)
        self.data=dict(verified=True,admin=True,crew=True,isolated_write=True,reader_pages=12,release='2.1.2',
                       source=self.a.sha,snapshot=gate.snapshot(p),revision=1,routes=1,writable=True)
        self.moves=[]
        self.enterContext(patch.object(gate,'yc',side_effect=self.mock))
    def mock(self,*args):
        if args[0]=='invoke': return self.data
        if args[1]=='set-tag':
            self.moves.append(args[3])
            return {}
        tag=args[-1]
        return dict(id=self.a.old if tag=='production' and not self.moves else self.a.new,
                    tags=[tag],function_id=gate.FUNCTION,runtime='python312',entrypoint='cloud_function.handler')
    def test_compare(self):
        self.a.promote=None
        gate.check(self.a)
        self.assertEqual(self.moves,[])
    def test_change(self):
        gate.check(self.a)
        self.assertEqual(self.moves,[self.a.new])
    def test_blocks(self):
        for k in list(self.data):
            with self.subTest(k=k),patch.dict(self.data,{k:False}):
                with self.assertRaises(ValueError): gate.check(self.a)
        self.a.single_writer=False
        with self.assertRaises(ValueError): gate.check(self.a)
        self.assertEqual(self.moves,[])
    def test_drift(self):
        with patch.object(gate,'current',side_effect=[self.a.old,self.a.new,'d'*20]):
            with self.assertRaises(ValueError): gate.check(self.a)
        self.assertEqual(self.moves,[])
    def test_watch(self):
        import watch
        def ok(_): return 200,{},b'ok'
        self.assertEqual(watch.monitor(1,0,fetch=ok),0)
        self.assertEqual(watch.monitor(1,0,'a'*40,fetch=ok),1)
        def marked(_): return 200,{'x-aelprod-revision':'a'*40},b'ok'
        self.assertEqual(watch.monitor(1,0,'a'*40,fetch=marked),0)
        def bad(_): raise TimeoutError()
        self.assertEqual(watch.monitor(1,0,fetch=bad),1)
if __name__=='__main__': unittest.main()
