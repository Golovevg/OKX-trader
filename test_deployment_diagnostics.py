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
    def test_invalid_halt_flag_is_not_healthy(self):
        import sqlite3
        with TemporaryDirectory() as t:
            path=Path(t)/"capital.sqlite"
            DurableCapital(path,Limits())
            for value in (2,-1,"bad"):
                with self.subTest(value=value),sqlite3.connect(path) as c:
                    c.execute("UPDATE capital_state SET halted=?",(value,))
                self.assertEqual(inspect_db(path)["state"],"invalid_state")
    def test_readonly_workspace_not_ready(self):
        from unittest.mock import patch
        with TemporaryDirectory() as t:
            with patch("deployment_diagnostics.os.access",return_value=False):
                r=report(t)
            self.assertIn("workspace_not_writable",r["issues"])
            self.assertFalse(r["deployment_preflight_ok"])
    def test_corrupt_database(self):
        with TemporaryDirectory() as t:
            p=Path(t)/"bad.sqlite";p.write_text("invalid sqlite")
            self.assertEqual(inspect_db(p)["state"],"unreadable")
    def test_no_secret_output(self):
        from unittest.mock import patch
        import os
        with TemporaryDirectory() as t,patch.dict(os.environ,{"OKX_DEMO_API_SECRET":"private-synthetic-value"}):
            self.assertNotIn("private-synthetic-value",str(report(t)))
