import tempfile
import unittest
from pathlib import Path
from decimal import Decimal as D
from execution_sim import ExecutionSimulator, Order
from recovery import save, restore, encode, decode

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'state.json'
        self.sim=ExecutionSimulator()
        self.sim.submit(Order('a','BTC',1,D(2),0))
        self.sim.tick('BTC',1,D(9),D(10),D(1))
    def test_roundtrip(self):
        save(self.path,self.sim); s,p=restore(self.path)
        self.assertEqual(p,self.path); self.assertTrue(s.halted)
        self.assertEqual(s.fills,self.sim.fills)
        self.assertEqual(s.orders['a'].status,'cancelled')
        self.assertEqual(s.tick('BTC',2,D(9),D(10),D(1)),[])
        with self.assertRaises(RuntimeError): s.submit(Order('b','BTC',1,D(1),2))
    def test_backup(self):
        save(self.path,self.sim); save(self.path,self.sim)
        self.path.write_bytes(b'broken'); s,p=restore(self.path)
        self.assertEqual(p.name,'state.json.bak'); self.assertTrue(s.halted)
        with self.assertRaises(ValueError): save(self.path,self.sim)
    def test_no_checkpoint(self):
        with self.assertRaises(ValueError): restore(self.path)
    def test_tamper(self):
        with self.assertRaises(ValueError): decode(encode(self.sim).replace(b'BTC',b'ETH'))
    def test_inconsistent_fill(self):
        self.sim.fills.clear()
        with self.assertRaises(ValueError): save(self.path,self.sim)

    def test_checksummed_envelope_preserves_exact_legacy_bytes(self):
        import hashlib
        from recovery import canonical, checksummed
        payload={'unicode':'решение','nested':[1,{'value':'0.001'}]}
        for key in ('state','payload'):
            expected=hashlib.sha256(canonical(payload)).hexdigest()
            data,digest=checksummed(payload,key)
            self.assertEqual(digest,expected)
            self.assertEqual(data,canonical({key:payload,'sha256':expected}))
