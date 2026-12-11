import tempfile
import unittest
from pathlib import Path
from decimal import Decimal as D
from equity_history import EquityHistory

class EquityHistoryValidationTests(unittest.TestCase):
    def test_invalid_stale_samples_are_rejected_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'equity.json'
            history=EquityHistory(path)
            self.assertTrue(history.append(100,D(100),D(101)))
            before=history.recent()
            published=path.read_bytes()
            for args in ((True,100,101),(99.5,100,101),(-1,100,101),
                         (99,'NaN',101),(100,100,'Infinity')):
                with self.subTest(args=args):
                    with self.assertRaisesRegex(ValueError,'invalid equity sample'):
                        history.append(*args)
                    self.assertEqual(history.recent(),before)
                    self.assertEqual(path.read_bytes(),published)
            self.assertFalse(history.append(99,100,101))
            self.assertFalse(history.append(100,100,101))
            self.assertTrue(history.append(101,102,102))
            restored=EquityHistory(path)
            self.assertEqual(restored.recent(),[[100,'100','101'],[101,'102','102']])

    def test_invalid_peak_rejected_on_append_and_legacy_migration(self):
        import json
        for equity,peak in ((0,0),(-1,-1),(101,100)):
            with self.subTest(equity=equity,peak=peak),tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'equity.json'
                history=EquityHistory(path)
                with self.assertRaisesRegex(ValueError,'invalid equity sample'):
                    history.append(100,equity,peak)
                self.assertEqual(history.recent(),[])
                legacy=Path(tmp)/'legacy.json'
                legacy.write_text(json.dumps([[100,equity,peak]]))
                with self.assertRaisesRegex(ValueError,'invalid equity sample'):
                    EquityHistory(legacy)
                self.assertFalse(legacy.with_suffix('.migrated').exists())
        with tempfile.TemporaryDirectory() as tmp:
            history=EquityHistory(Path(tmp)/'equity.json')
            self.assertTrue(history.append(100,-1,100))
            self.assertTrue(history.append(101,100,100))
