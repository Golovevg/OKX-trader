import unittest
from unittest.mock import patch
from strategies import required_bars
from strategy_router import Scanner,Rule

class ResearchQuality(unittest.TestCase):
    def test_strategy_minimums(self):
        self.assertEqual(required_bars("donchian"),21)
        self.assertEqual(required_bars("momentum"),61)
        self.assertEqual(required_bars("ema_trend"),200)
        self.assertEqual(required_bars("pullback"),200)
    def test_short_history_no_flat_signal(self):
        from test_strategy_router import RouterTests
        t=RouterTests();t.setUp()
        s=Scanner(t.rt,[Rule("BTC","momentum",1000)])
        from unittest.mock import Mock
        t.rt.apply_signal=Mock()
        s.scan({("BTC",1000):[[0,100,101,99,100,0,0,0,"1"]]},{"BTC":t.q},1000)
        self.assertEqual(s.states[("BTC","momentum",1000)].count,1)
        t.rt.apply_signal.assert_not_called()
        self.assertEqual(t.calls,[])

    def test_rule_parameters_are_immutable(self):
        params={"lookback":60}
        rule=Rule("BTC","momentum",1000,parameters=params)
        params["lookback"]=1
        self.assertEqual(rule.parameters["lookback"],60)
        with self.assertRaises(TypeError):
            rule.parameters["lookback"]=1
