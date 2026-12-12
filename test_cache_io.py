import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal as D
from execution_sim import Order, Fill, ExecutionSimulator
from position_ledger import Ledger
from risk_engine import RiskEngine
from runtime_cache import WorkingCache, DiskMap, DiskSet, bind_runtime
from runtime_history import preview, fill_record

class CacheIOTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cache=WorkingCache(self.root); self.addCleanup(self.cache.close)

    def test_map_insert_update_order_and_count(self):
        m=DiskMap(self.cache,'sample')
        m['a']=1; m['b']=2; m['a']=3; m['a']=3
        self.assertEqual(list(m.items()),[('a',3),('b',2)])
        self.assertEqual(len(m),2)
        del m['a']; self.assertEqual(len(m),1)
        m['a']=4; self.assertEqual(list(m),['b','a'])
        self.assertEqual(m.get_many(['a','b','a']),{'a':4,'b':2})
        self.assertEqual(m.get_many([]),{})
        with self.assertRaises(KeyError):m.get_many(['b','missing'])

    def test_new_insert_single_statement_and_unchanged_no_changes(self):
        m=DiskMap(self.cache,'sample'); statements=[]
        self.cache.db.set_trace_callback(statements.append)
        try:
            m['x']='a'
            self.assertEqual(len(statements),1)
            changes=self.cache.db.total_changes
            m['x']='a'
            self.assertEqual(self.cache.db.total_changes,changes)
            m['x']='b'
            self.assertEqual(self.cache.db.total_changes,changes+1)
        finally:self.cache.db.set_trace_callback(None)
        self.assertEqual(m['x'],'b')
        self.assertEqual(len(m),1)

    def test_set_duplicate_tuple_key(self):
        s=DiskSet(self.cache,'seen')
        s.add(('order',1));s.add(('order',1))
        self.assertEqual(len(s),1)
        self.assertIn(('order',1),s)
        s.discard(('order',1));self.assertEqual(len(s),0)

    def test_batch_across_chunk_boundary(self):
        m=DiskMap(self.cache,'sample')
        for i in range(205):m[str(i)]=i
        self.assertEqual(m.get_many(str(i) for i in range(205)),dict((str(i),i) for i in range(205)))

    def test_preview_identical_and_bounded_sql(self):
        sim=ExecutionSimulator(); ledger=Ledger(D(10000));risk=RiskEngine()
        cache=bind_runtime(sim,ledger,risk,self.root);self.addCleanup(cache.close)
        for i in range(150):
            key=str(i);sim.submit(Order(key,'BTC' if i%2 else 'ETH',1 if i%3 else -1,D(1),i*2))
            sim.fills.append(Fill(order_id=key,quantity=D(1),price=D(100),fee=D('.05'),timestamp_ms=i*2+1))
        expected=[fill_record(sim,f) for f in sim.fills[-100:]]
        statements=[];cache.db.set_trace_callback(statements.append)
        try:actual=preview(sim)
        finally:cache.db.set_trace_callback(None)
        self.assertEqual(actual,expected)
        self.assertEqual(len(statements),2)
        del sim.orders['149']
        with self.assertRaises(KeyError):preview(sim)

if __name__=='__main__':unittest.main()
