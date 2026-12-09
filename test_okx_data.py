import unittest
from unittest.mock import patch
from okx_data import collect,validate
S=300000
def row(t,confirm='1'): return [str(t),'10','12','9','11','1','1','10',confirm]
class Tests(unittest.TestCase):
 @patch('okx_data.time.sleep')
 def test_pages(self,_):
  pages=iter([[row(3*S),row(2*S)],[row(S),row(0)]])
  rows=collect('BTC-USDT','5m',0,4*S,lambda *_:next(pages))
  self.assertTrue(validate(rows,'5m',0,4*S)['complete'])
 @patch('okx_data.time.sleep')
 def test_unconfirmed(self,_):
  rows=collect('BTC-USDT','5m',0,2*S,lambda *_:[row(S,'0'),row(0)])
  self.assertEqual(validate(rows,'5m',0,2*S)['missing'],1)
 def test_invalid(self):
  r=row(0);r[2]='8'
  with self.assertRaises(ValueError):validate([r],'5m',0,S)
 def test_stalled(self):
  with self.assertRaises(RuntimeError):collect('BTC-USDT','5m',0,S,lambda *_:[row(S)])
if __name__=='__main__':unittest.main()
