import unittest
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import patch
from strategy_router import Scanner, Rule, Quote
from strategies import Signal
from risk_engine import Decision

class RouterTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.rt=SimpleNamespace(risk=SimpleNamespace(limits=SimpleNamespace(max_age_ms=15000)),sim=SimpleNamespace(fee=D('.0005')),submit=self.submit)
        self.q=Quote(1000,D(99),D(100),'crypto',D(1),D(1),D(1),D(1))
        self.rows=[[i*1000,100,101,99,100,0,0,0,'1'] for i in range(-60,1)]+[[1000,100,101,99,100,0,0,0,'0']]
    def submit(self,r,target,now):
        self.calls.append(r); return Decision(True,'reserved',D(1))
    def test_closed_and_duplicate(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
        with patch('strategy_router.signals',return_value=[Signal(0,1,5)]) as f:
            for _ in range(2): s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
            self.assertEqual(len(f.call_args.args[0]),61)
        self.assertEqual(len(self.calls),1)
    def test_conflict(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000),Rule('BTC','donchian',1000)])
        with patch('strategy_router.signals',side_effect=[[Signal(0,1,5)],[Signal(0,-1,5)]]):
            s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        self.assertFalse(self.calls)
    def test_priority(self):
        s=Scanner(self.rt,[Rule('BTC','momentum',1000),Rule('BTC','donchian',1000,2)])
        with patch('strategy_router.signals',return_value=[Signal(0,1,5)]):
            s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
        self.assertIn('donchian',self.calls[0].id)

    def test_spread_allowance_in_risk_request(self):
        for side in (-1,1):
            with self.subTest(side=side):
                self.calls.clear()
                s=Scanner(self.rt,[Rule('BTC','momentum',1000)])
                with patch('strategy_router.signals',return_value=[Signal(0,side,5)]):
                    s.scan({('BTC',1000):self.rows},{'BTC':self.q},1000)
                self.assertEqual(len(self.calls),1)
                self.assertEqual(self.calls[0].slippage,D(1)/D(99))
