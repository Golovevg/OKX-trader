import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from multi_runtime import MultiRuntime
from risk_engine import Request
class Store:
    paused=False
    def status(self): return dict(mode='research',paused=self.paused)
class MultiTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup); self.p=Path(t.name)/'state'; self.store=Store(); self.r=MultiRuntime(self.p,self.store,D(10000))
    def req(self,i,side=1): return Request(i,i,'crypto',side,D(100),D(100-10*side),D(1),D(1),D(1),D(1),D('.0005'),D(0),0)
    def enter(self):
        self.assertTrue(self.r.submit(self.req('BTC'),D(120),0).accepted)
        self.assertTrue(self.r.submit(self.req('ETH',-1),D(80),0).accepted)
        self.r.tick('BTC',1,D(99),D(100),D(100)); self.r.tick('ETH',1,D(100),D(101),D(100))
    def test_parallel_pause_exit(self):
        self.enter(); self.assertEqual(len(self.r.meta),2); self.store.paused=True
        self.r.tick('BTC',2,D(120),D(121),D(100)); self.r.tick('BTC',3,D(119),D(120),D(100)); self.assertNotIn('BTC',self.r.meta); self.assertIn('ETH',self.r.meta)
    def test_backup(self):
        self.enter(); self.r.persist(); self.p.write_bytes(b'broken'); r=MultiRuntime(self.p,self.store,D(10000)); self.assertTrue(r.sim.halted); self.assertEqual(r.ledger.positions,self.r.ledger.positions)
    def test_limit(self):
        self.r.max_positions=1; self.assertTrue(self.r.submit(self.req('BTC'),D(120),0).accepted); self.assertFalse(self.r.submit(self.req('ETH'),D(120),0).accepted)

    def test_marked_position_risk_blocks_new_entry(self):
        self.assertTrue(self.r.submit(self.req('BTC'),D(150),0).accepted)
        self.r.tick('BTC',1,D(99),D(100),D(100))
        self.r.tick('BTC',2,D(119),D(120),D(100))
        self.assertEqual(self.r.submit(self.req('ETH'),D(120),2).reason,'insufficient_budget')
    def test_stale_open_position_blocks_new_entry(self):
        from dataclasses import replace
        self.assertTrue(self.r.submit(self.req('BTC'),D(150),0).accepted)
        self.r.tick('BTC',1,D(99),D(100),D(100))
        req=replace(self.req('ETH'),quote_ms=15002)
        self.assertEqual(self.r.submit(req,D(120),15002).reason,'unreconciled_or_stale_exposure')
        self.assertTrue(self.r.risk.halted)

    def test_clean_flat_shutdown_seal_is_one_use(self):
        self.store.paused=True
        self.r.persist(clean_shutdown=True)
        restored=MultiRuntime(self.p,self.store,D(10000))
        self.assertFalse(restored.risk.halted)
        self.assertFalse(restored.sim.halted)
        self.assertFalse(restored.ready())
        self.store.paused=False
        self.assertTrue(restored.ready())
        crashed=MultiRuntime(self.p,self.store,D(10000))
        self.assertTrue(crashed.risk.halted)
    def test_clean_seal_rejects_open_or_halted_state(self):
        with self.assertRaises(ValueError): self.r.persist(clean_shutdown=True)
        self.enter(); self.store.paused=True
        with self.assertRaises(ValueError): self.r.persist(clean_shutdown=True)
    def test_backup_clean_seal_never_reenables_entries(self):
        self.store.paused=True
        self.r.persist(clean_shutdown=True)
        self.r.persist()
        self.p.write_bytes(b'broken')
        restored=MultiRuntime(self.p,self.store,D(10000))
        self.assertTrue(restored.risk.halted)

    def test_identical_checkpoint_does_not_rewrite(self):
        from unittest.mock import patch
        with patch('multi_runtime.atomic_write') as write:
            self.r.persist()
            write.assert_not_called()
        self.r.tick('BTC',1,D(99),D(100),D(100))
        self.assertEqual(MultiRuntime.read(self.p)['version'],1)
        self.p.write_bytes(b'broken')
        with self.assertRaises((ValueError,KeyError)):
            self.r.persist()
        self.assertTrue(self.r.risk.halted)

    def test_repeat_checkpoint_refreshes_lagging_backup_only(self):
        from unittest.mock import patch
        self.enter()
        backup=self.p.with_name(self.p.name+'.bak')
        self.assertNotEqual(backup.read_bytes(),self.p.read_bytes())
        from recovery import atomic_write
        with patch('multi_runtime.atomic_write',wraps=atomic_write) as write:
            self.r.persist()
            self.assertEqual(write.call_count,1)
            self.assertEqual(write.call_args.args[0],backup)
        self.assertEqual(backup.read_bytes(),self.p.read_bytes())
        with patch('multi_runtime.atomic_write') as write:
            self.r.persist()
            write.assert_not_called()

    def test_clean_seal_rejects_changed_limits(self):
        from risk_engine import Limits
        self.store.paused=True
        self.r.persist(clean_shutdown=True)
        restored=MultiRuntime(self.p,self.store,D(10000),limits=Limits(drawdown=D('.1')))
        self.assertTrue(restored.risk.halted)
        self.assertFalse(restored.ready())
    def test_clean_seal_rejects_excessive_drawdown(self):
        self.store.paused=True
        self.r.peak=D(20000)
        with self.assertRaises(ValueError): self.r.persist(clean_shutdown=True)
    def test_clean_seal_requires_paused_store_on_restore(self):
        self.store.paused=True
        self.r.persist(clean_shutdown=True)
        self.store.paused=False
        restored=MultiRuntime(self.p,self.store,D(10000))
        self.assertTrue(restored.risk.halted)
        self.assertFalse(restored.ready())
