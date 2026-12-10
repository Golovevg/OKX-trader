import unittest
from unittest.mock import patch
from operational_reports import export_csv,shortlist
class ReportTests(unittest.TestCase):
    def test_csv_and_shortlist(self):
        row={"id":"abc","instruments":["BTC-USDT"],"rank":1,"eligible":True,"trade_count":4,"sharpe":1.2,"profit_factor":"2","profit_factor_state":"finite","halted":False}
        with patch("operational_reports.comparison",return_value={"groups":[{"scope":"x","rows":[row]}]}):
            self.assertIn("BTC-USDT",export_csv())
            self.assertFalse(shortlist()[0]["paper_authorized"])
    def test_empty(self):
        with patch("operational_reports.comparison",return_value={"groups":[]}):
            self.assertEqual(shortlist(),[])
