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
    def test_malformed_primary_metadata_falls_back_to_backup(self):
        from recovery import checksummed,atomic_write
        self.enter(); self.r.persist()
        original=MultiRuntime.read_envelope(self.p)
        for changes in ({'marks':[]},{'meta':[]},
                        {'meta':{**original['meta'],'BTC':{**original['meta']['BTC'],'entry':'missing'}}},
                        {'meta':{**original['meta'],'BTC':{**original['meta']['BTC'],'exit':'ETH'}}}):
            with self.subTest(changes=changes):
                atomic_write(self.p,checksummed({**original,**changes})[0])
                restored=MultiRuntime(self.p,self.store,D(10000))
                self.assertTrue(restored.risk.halted)
                self.assertEqual(restored.ledger.positions,self.r.ledger.positions)
                self.assertEqual(MultiRuntime.read_envelope(self.p),original)
    def test_stale_trigger_does_not_create_exit(self):
        self.assertTrue(self.r.submit(self.req('BTC'),D(120),0).accepted)
        self.r.tick('BTC',1,D(99),D(100),D(1))
        with self.assertRaises(ValueError):
            self.r.tick('BTC',1,D(80),D(81),D(1))
        self.assertIsNone(self.r.meta['BTC']['exit'])
        self.assertNotIn('exit:BTC',self.r.sim.orders)
        self.assertTrue(self.r.risk.halted)
        self.assertTrue(self.r.sim.halted)
        self.assertEqual(self.r.ledger.positions['BTC'].quantity,D(1))

    def test_invalid_depth_trigger_does_not_create_exit(self):
        for bids,asks in (
            ([(D(80),D(1)),(D(81),D(1))],[(D(81),D(1))]),
            ([(D(80),D(1))],[(D(81),D(1)),(D(81),D(2))]),
            ([(D(79),D(1))],[(D(81),D(1))]),
        ):
            with self.subTest(bids=bids,asks=asks), TemporaryDirectory() as tmp:
                r=MultiRuntime(Path(tmp)/'state',Store(),D(10000))
                self.assertTrue(r.submit(self.req('BTC'),D(120),0).accepted)
                r.tick('BTC',1,D(99),D(100),D(1))
                with self.assertRaises(ValueError):
                    r.tick('BTC',2,D(80),D(81),D(1),book=(bids,asks))
                self.assertIsNone(r.meta['BTC']['exit'])
                self.assertNotIn('exit:BTC',r.sim.orders)
                self.assertTrue(r.risk.halted)
                self.assertEqual(r.ledger.positions['BTC'].quantity,D(1))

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
    def test_clean_seal_rejects_nonboolean_without_mutating_checkpoint(self):
        self.store.paused=True
        backup=self.p.with_name(self.p.name+'.bak')
        before=(self.p.read_bytes(),backup.read_bytes())
        for invalid in (0,1,None,'true','false'):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    self.r.persist(clean_shutdown=invalid)
                self.assertEqual((self.p.read_bytes(),backup.read_bytes()),before)
                self.assertFalse(self.r.risk.halted)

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
        self.assertEqual(MultiRuntime.read(self.p)['version'],2)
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

    def test_checkpoint_history_grows_without_growing_snapshot(self):
        import json
        from execution_sim import Order
        r=self.r
        def roundtrips(start,end):
            for i in range(start,end):
                t=i*4
                for oid,side,ts in [(f'in:{i}',1,t),(f'out:{i}',-1,t+2)]:
                    r.sim.submit(Order(oid,'BTC',side,D(1),ts))
                    for f in r.sim.tick('BTC',ts+1,D(99),D(100),D(1)):
                        r.ledger.apply(r.sim.orders[f.order_id],f)
                r.persist()
        roundtrips(0,60); initial=self.p.stat().st_size
        roundtrips(60,160)
        self.assertLess(self.p.stat().st_size,initial*1.1)
        self.assertNotIn('sim',json.loads(self.p.read_bytes())['state'])
        recovered=MultiRuntime(self.p,self.store,D(10000))
        self.assertEqual(recovered.sim.fills,r.sim.fills)
        self.assertEqual(recovered.sim.orders,r.sim.orders)
        self.assertEqual(recovered.account(),r.account())
        self.assertTrue(recovered.risk.halted)

    def test_legacy_checkpoint_migrates_without_losing_history(self):
        from recovery import checksummed, atomic_write
        import json
        self.enter()
        state=MultiRuntime.read(self.p)
        legacy={k:v for k,v in state.items() if k not in ('history_head','history_preview','sim_settings','cash_count','cash_total')}
        legacy['version']=1
        atomic_write(self.p,checksummed(legacy)[0])
        old=MultiRuntime(self.p,self.store,D(10000))
        self.assertEqual(old.sim.fills,self.r.sim.fills)
        self.assertTrue(old.risk.halted)
        old.persist()
        self.assertEqual(json.loads(self.p.read_bytes())['state']['version'],2)
        again=MultiRuntime(self.p,self.store,D(10000))
        self.assertEqual(again.sim.fills,self.r.sim.fills)

    def test_history_cannot_rewrite_prior_order_identity(self):
        from recovery import checksummed,atomic_write,record_row
        self.enter(); self.r.persist()
        original=MultiRuntime.read_envelope(self.p)
        raw=record_row(self.r.sim.orders['BTC'])
        for changes in ({'submitted_ms':1},{'instrument':'OTHER'},{'quantity':'999','status':'partial'}):
            with self.subTest(changes=changes):
                head=self.r.history.append(original['history_head'],[{**raw,**changes}],[])
                atomic_write(self.p,checksummed({**original,'history_head':head})[0])
                restored=MultiRuntime(self.p,self.store,D(10000))
                self.assertTrue(restored.risk.halted)
                self.assertEqual(MultiRuntime.read_envelope(self.p),original)
                self.assertEqual(restored.ledger.positions,self.r.ledger.positions)
    def test_history_head_corruption_recovers_previous_checkpoint(self):
        import json,sqlite3
        self.enter()
        self.r.tick('BTC',2,D(99),D(100),D(100))
        self.r.apply_signal('BTC',-1,2)
        head=json.loads(self.p.read_bytes())['state']['history_head']
        with sqlite3.connect(self.r.history.path) as conn:
            conn.execute("UPDATE segments SET payload=? WHERE digest=?",(b'bad',head))
        restored=MultiRuntime(self.p,self.store,D(10000))
        self.assertTrue(restored.risk.halted)
        self.assertEqual(restored.ledger.positions,self.r.ledger.positions)
        self.assertNotIn('exit:BTC',restored.sim.orders)

    def test_disk_backed_working_history_preserves_duplicate_and_fill_checks(self):
        from runtime_cache import DiskMap,DiskFills,DiskSet
        from execution_sim import Order
        r=self.r
        self.assertIsInstance(r.sim.orders,DiskMap)
        self.assertIsInstance(r.sim.fills,DiskFills)
        self.assertIsInstance(r.ledger.seen,DiskSet)
        self.assertIsInstance(r.risk.seen,DiskSet)
        r.sim.submit(Order('history','BTC',1,D(1),0))
        f=r.sim.tick('BTC',1,D(99),D(100),D(1))[0]
        r.ledger.apply(r.sim.orders[f.order_id],f)
        with self.assertRaises(ValueError): r.ledger.apply(r.sim.orders[f.order_id],f)
        with self.assertRaises(ValueError): r.sim.submit(Order('history','BTC',1,D(1),2))
        self.assertEqual(r.sim.fills[-1],f)
        self.assertEqual(r.sim.fills[-100:],[f])

    def test_segmented_startup_streams_without_full_history_export(self):
        from unittest.mock import patch
        from runtime_history import History
        self.enter()
        with patch.object(History,'load',side_effect=AssertionError('full history export')),patch.object(MultiRuntime,'read',side_effect=AssertionError('full checkpoint export')):
            recovered=MultiRuntime(self.p,self.store,D(10000))
        self.assertEqual(recovered.sim.fills,self.r.sim.fills)
        self.assertEqual(recovered.account(),self.r.account())
        self.assertTrue(recovered.risk.halted)

    def test_funding_history_is_disk_backed_and_balance_restores(self):
        from runtime_cache import DiskMap
        from execution_sim import Order
        r=self.r
        r.sim.submit(Order('funding-entry','BTC',1,D(1),0))
        f=r.sim.tick('BTC',1,D(99),D(100),D(1))[0]
        r.ledger.apply(r.sim.orders[f.order_id],f)
        r.meta['BTC']=dict(entry='funding-entry',stop='90',target='120',leverage='1',exit=None)
        r.marks['BTC']=D(100)
        self.assertIsInstance(r.cash_events,DiskMap)
        for t in range(2,42):
            self.assertTrue(r.accrue_funding('BTC',t,D(100),D('.0001')))
        self.assertEqual(r.account()['cash_adjustments'],D('-.4'))
        state=MultiRuntime.read_envelope(self.p)
        self.assertNotIn('cash_events',state)
        self.assertEqual(state['cash_count'],40)
        restored=MultiRuntime(self.p,self.store,D(10000))
        self.assertEqual(restored.account(),r.account())
        self.assertFalse(restored.accrue_funding('BTC',41,D(100),D('.0001')))
        with self.assertRaises(ValueError): restored.accrue_funding('BTC',41,D(100),D('.0002'))
        self.assertEqual(len(restored.cash_events),40)

    def test_history_missing_fill_rejects_validly_hashed_segment(self):
        from runtime_history import History
        from execution_sim import Order,ExecutionSimulator
        from position_ledger import Ledger
        from recovery import record_row
        from dataclasses import replace
        history=History(self.p.with_name('isolated'))
        order=Order('a','BTC',1,D(2),0)
        head=history.append(None,[record_row(replace(order,filled=D(1),status='partial'))],[])
        with self.assertRaisesRegex(ValueError,'fill totals mismatch'):
            history.restore(head,{'last':{'BTC':1}},ExecutionSimulator(),Ledger(D(10000)),{})

    def test_cash_index_read_failure_latches_risk_even_if_cancel_fails(self):
        import sqlite3
        from unittest.mock import patch
        from runtime_cache import DiskMap
        r=self.r
        r.persist()
        checkpoint=self.p.read_bytes()
        with patch.object(DiskMap,'__contains__',side_effect=sqlite3.OperationalError('cash read failed')),patch.object(r.sim,'halt',side_effect=sqlite3.OperationalError('cancel failed')):
            with self.assertRaisesRegex(sqlite3.OperationalError,'cash read failed'):
                r.record_cash_events({'funding:BTC:1':{'amount':'1'}})
        self.assertTrue(r.risk.halted)
        self.assertEqual(r._cash_total,D(0))
        self.assertEqual(self.p.read_bytes(),checkpoint)
        self.assertFalse(r.submit(self.req('BTC'),D(120),0).accepted)
