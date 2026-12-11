import unittest
from okx_reference import funding,instruments,timestamp

class ReferenceTests(unittest.TestCase):
    def test_pagination(self):
        rows=[{'instId':'BTC-USDT-SWAP','fundingTime':str(t),'realizedRate':'.001'} for t in (100,200,300)]
        def get(p,a): return [r for r in rows if int(r['fundingTime'])<int(a['after'])][-2:][::-1]
        x=funding('BTC-USDT-SWAP',100,400,get,lambda _:None)
        self.assertEqual([r['fundingTime'] for r in x['records']],[100,200,300]);self.assertTrue(x['reached_start']);self.assertFalse(x['coverage_verified'])
    def test_fractional_funding_time(self):
        r={'instId':'BTC-USDT-SWAP','fundingTime':200.5,'realizedRate':'.001'}
        with self.assertRaises(ValueError):funding('BTC-USDT-SWAP',100,400,lambda *_:[r],lambda _:None)
    def test_missing_history(self):
        x=funding('BTC-USDT-SWAP',100,400,lambda p,a:[],lambda _:None)
        self.assertFalse(x['reached_start'])
    def test_reject_estimate(self):
        with self.assertRaises(KeyError): funding('BTC-USDT-SWAP',100,400,lambda p,a:[{'instId':'BTC-USDT-SWAP','fundingTime':'200','fundingRate':'.001'}],lambda _:None)
    def test_stalled(self):
        with self.assertRaises(ValueError): funding('BTC-USDT-SWAP',100,400,lambda p,a:[{'fundingTime':a['after']}],lambda _:None)
    def test_current_specs(self):
        r={'instType':'SWAP','instId':'BTC-USDT-SWAP','lotSz':'.01','minSz':'.01','tickSz':'.1','ctVal':'.01'}
        x=instruments('SWAP',lambda p,a:[r]);self.assertFalse(x['historical_specs_verified']);self.assertEqual(x['records'],[r])
    def test_invalid_specs(self):
        with self.assertRaises(ValueError): instruments('SPOT',lambda p,a:[{'instType':'SPOT','instId':'BTC-USDT','lotSz':'0','minSz':'1','tickSz':'1'}])
    def test_timezone(self):
        self.assertEqual(timestamp('2026-01-01T03:00:00+03:00'),timestamp('2026-01-01T00:00:00Z'))
