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
 @patch('okx_data.time.sleep')
 def test_timestamp_integrity(self,_):
  from okx_data import ms
  for bad in (True,0.5,'0.5','+0',' 0'):
   r=row(0);r[0]=bad
   with self.subTest(bad=bad):
    with self.assertRaises(ValueError):validate([r],'5m',0,S)
    with self.assertRaises(ValueError):collect('BTC-USDT','5m',0,S,lambda *_:[r])
  self.assertEqual(ms('2026-01-01T03:00:00+03:00'),ms('2026-01-01T00:00:00Z'))
  self.assertEqual(ms('2026-01-01T00:00:00.001Z')-ms('2026-01-01T00:00:00Z'),1)
  with self.assertRaises(ValueError):ms('2026-01-01T00:00:00.0001Z')
 def test_invalid(self):
  r=row(0);r[2]='8'
  with self.assertRaises(ValueError):validate([r],'5m',0,S)
 @patch('okx_data.time.sleep')
 def test_mixed_cursor_page_rejected(self,_):
  pages=iter([[row(3*S),row(2*S)],[row(2*S),row(S),row(0)]])
  with self.assertRaisesRegex(ValueError,'outside requested cursor'):
   collect('BTC-USDT','5m',0,4*S,lambda *_:next(pages))
 def test_stalled(self):
  with self.assertRaises(RuntimeError):collect('BTC-USDT','5m',0,S,lambda *_:[row(S)])
class PublicHttpTests(unittest.TestCase):
 @patch('okx_data.urllib.request.urlopen')
 def test_headers(self,open_url):
  from okx_data import public_get
  import io
  open_url.return_value=io.BytesIO(b'{"code":"0","data":[1]}')
  self.assertEqual(public_get('/api/v5/public/time',{},'https://openapi.okx.com'),[1])
  req=open_url.call_args.args[0]
  self.assertEqual(req.get_header('User-agent'),'curl/8.0')
  self.assertEqual(req.get_header('Accept'),'application/json')
 @patch('okx_data.time.sleep')
 @patch('okx_data.urllib.request.urlopen')
 def test_forbidden(self,open_url,sleep):
  from okx_data import public_get
  from urllib.error import HTTPError
  open_url.side_effect=HTTPError('https://openapi.okx.com',403,'Forbidden',{},None)
  with self.assertRaisesRegex(RuntimeError,'HTTP 403'): public_get('/api/v5/public/time',{})
  self.assertEqual(open_url.call_count,1)
  sleep.assert_not_called()
 @patch('okx_data.time.sleep')
 @patch('okx_data.urllib.request.urlopen')
 def test_retry(self,open_url,sleep):
  from okx_data import public_get
  from urllib.error import HTTPError
  import io
  open_url.side_effect=[HTTPError('https://openapi.okx.com',429,'Rate limit',{'Retry-After':'3'},None),io.BytesIO(b'{"code":"0","data":[]}')]
  self.assertEqual(public_get('/api/v5/public/time',{}),[])
  sleep.assert_called_once_with(3)
 def test_invalid_base(self):
  from okx_data import public_get
  with self.assertRaises(ValueError): public_get('/api/v5/public/time',{},'https://example.com')
if __name__=='__main__':unittest.main()
