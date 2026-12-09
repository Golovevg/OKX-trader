import unittest
from unittest.mock import MagicMock
from state_store import StateStore, canonical

class StateStoreTests(unittest.TestCase):
    def setUp(self):
        self.conn=MagicMock()
        self.cur=self.conn.cursor.return_value.__enter__.return_value
        self.store=StateStore(self.conn)
    def test_hash_stable(self):
        self.assertEqual(self.store.save_result({'mode':'scenario_only','x':1}),self.store.save_result({'x':1,'mode':'scenario_only'}))
    def test_reject_live_and_nan(self):
        for p in ({'mode':'live'},{'mode':'scenario_only','x':float('nan')}):
            with self.assertRaises(ValueError): self.store.save_result(p)
        self.cur.execute.assert_not_called()
    def test_missing_state(self):
        self.cur.fetchone.return_value=None
        with self.assertRaises(RuntimeError): self.store.status()
    def test_state_audit(self):
        self.cur.fetchone.return_value=(2,)
        self.assertEqual(self.store.set_paused(True,1,'operator'),2)
        self.assertEqual(self.cur.execute.call_args.args[1],(2,True,'operator'))
    def test_stale(self):
        self.cur.fetchone.return_value=None
        with self.assertRaises(RuntimeError): self.store.set_paused(False,1,'operator')
        self.assertEqual(self.cur.execute.call_count,1)
    def test_invalid_revision(self):
        with self.assertRaises(ValueError): self.store.set_paused(True,True,'operator')
        self.cur.execute.assert_not_called()
    def test_migrate(self):
        self.store.migrate()
        self.assertEqual(self.cur.execute.call_count,2)
