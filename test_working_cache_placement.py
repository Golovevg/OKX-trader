import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal as D
from unittest.mock import patch
from collections import namedtuple
from runtime_cache import WorkingCache, MIN_FREE_BYTES
from multi_runtime import MultiRuntime
from paper_analytics import TradeStats

class Store:
    def status(self): return dict(mode='research',paused=False)

class WorkingCachePlacementTests(unittest.TestCase):
    def test_explicit_private_cache_and_cleanup(self):
        with TemporaryDirectory() as d:
            a=WorkingCache(d); b=WorkingCache(d)
            try:
                self.assertNotEqual(a.path,b.path)
                self.assertEqual(a.path.parent.parent,Path(d).resolve())
                self.assertEqual(Path(a.one('PRAGMA database_list')[2]),a.path)
                self.assertEqual(a.one('PRAGMA cache_size')[0],-2048)
                self.assertGreater(a.metrics()['free_bytes'],MIN_FREE_BYTES)
                p=a.path
            finally:
                a.close(); b.close()
            self.assertFalse(p.exists())
    def test_no_ram_filesystem_fallback(self):
        with TemporaryDirectory() as d,patch('runtime_cache.filesystem_type',return_value='tmpfs'):
            with self.assertRaisesRegex(ValueError,'non-RAM-backed'): WorkingCache(d)
    def test_low_disk_blocks_new_cache(self):
        with TemporaryDirectory() as d,patch('runtime_cache.shutil.disk_usage',return_value=namedtuple('Usage','total used free')(100,99,1)):
            with self.assertRaisesRegex(OSError,'free space'): WorkingCache(d)
    def test_persist_low_space_fails_closed(self):
        with TemporaryDirectory() as d:
            r=MultiRuntime(Path(d)/'state.json',Store(),D('10000'))
            try:
                before=r.path.read_bytes()
                with patch.object(r._cache,'check_space',side_effect=OSError('disk full')):
                    with self.assertRaises(OSError): r.persist()
                self.assertTrue(r.risk.halted and r.sim.halted)
                self.assertEqual(before,r.path.read_bytes())
            finally: r._cache.close()
    def test_recovery_rebuilds_private_cache_and_analytics_location(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'state.json'
            r=MultiRuntime(p,Store(),D('10000'))
            stats=TradeStats()
            try:
                stats.update(r)
                self.assertEqual(stats.ledger.seen.map.cache.directory,Path(d).resolve())
                self.assertEqual(r._cache.directory,Path(d).resolve())
                r.telemetry.sample()
                self.assertEqual(r.telemetry.snapshot()['process']['working_cache']['minimum_free_bytes'],MIN_FREE_BYTES)
                original=r._cache.path
                # A stale cache is not authoritative, even if it is still open.
                recovered=MultiRuntime(p,Store(),D('10000'))
                try:
                    self.assertNotEqual(original,recovered._cache.path)
                    self.assertEqual(r.account(),recovered.account())
                    self.assertTrue(recovered.recovered and recovered.risk.halted)
                finally: recovered._cache.close()
            finally:
                if stats.ledger is not None: stats.ledger.seen.map.cache.close()
                r._cache.close()

if __name__=='__main__': unittest.main()
