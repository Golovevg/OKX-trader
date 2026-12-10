import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from deployment_diagnostics import report,inspect_db
from durable_capital import DurableCapital
from risk_engine import Limits

class DiagnosticsTests(unittest.TestCase):
    def test_missing_no_creation(self):
        with TemporaryDirectory() as t:
            root=Path(t)/"absent";r=report(root)
            self.assertFalse(root.exists());self.assertFalse(r["deployment_preflight_ok"])
            self.assertFalse(r["trading_enabled"])
    def test_readonly_capital(self):
        with TemporaryDirectory() as t:
            root=Path(t);d=root/"demo_state";d.mkdir();path=d/"capital.sqlite"
            c=DurableCapital(path,Limits());before=path.read_bytes()
            r=report(root)
            self.assertEqual(r["capital"]["state"],"ok")
            self.assertTrue(r["capital"]["halted"])
            self.assertFalse(r["capital"]["policy_configured"])
            self.assertEqual(path.read_bytes(),before)
    def test_corrupt_database(self):
        with TemporaryDirectory() as t:
            p=Path(t)/"bad.sqlite";p.write_text("invalid sqlite")
            self.assertEqual(inspect_db(p)["state"],"unreadable")
    def test_no_secret_output(self):
        from unittest.mock import patch
        import os
        with TemporaryDirectory() as t,patch.dict(os.environ,{"OKX_DEMO_API_SECRET":"private-synthetic-value"}):
            self.assertNotIn("private-synthetic-value",str(report(t)))
