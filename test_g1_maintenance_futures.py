import unittest
from decimal import Decimal as D
from dataclasses import replace
from portfolio_v3 import Instrument,Series,simulate_portfolio
from strategies import Signal

class MaintenanceFutures(unittest.TestCase):
    def series(self,market='futures',expiry=1200000,rate=D('.05'),carry=D(0),low='99'):
        rows=[[str(i*300000),'100','101',low if i==1 else '99','100','1','1','100','1'] for i in range(3)]
        return Series(Instrument(market,'crypto',D('.001'),D('.001'),D(1),D('.001'),D(0),D(3),rate,expiry),rows,{'s':[Signal(i*300000,1,10) for i in range(3)]},[carry]*3)
    def test_futures(self):
        r=simulate_portfolio({'BTC':self.series()},'5m')
        self.assertEqual(len(r['trades']),1);self.assertEqual(r['carry'],0)
        self.assertEqual(r['maintenance_mode'],'explicit_scenario')
    def test_expiry_and_carry(self):
        for s in (self.series(expiry=900000),self.series(expiry=None),self.series(carry=D('.001'))):
            with self.assertRaises(ValueError):simulate_portfolio({'BTC':s},'5m')
    def test_conservative_maintenance_stress(self):
        r=simulate_portfolio({'BTC':self.series(low='50')},'5m')
        self.assertTrue(r['halted']);self.assertEqual(r['trades'][0]['reason'],'maintenance_stress')
    def test_invalid_rate(self):
        with self.assertRaises(ValueError):simulate_portfolio({'BTC':self.series(rate=D('.5'))},'5m')
