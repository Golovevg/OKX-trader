import unittest
from decimal import Decimal as D
from dataclasses import replace
from demo_adapter import DemoOrder, build_demo_request, parse_ack

class DemoTests(unittest.TestCase):
    def setUp(self): self.order=DemoOrder('BTC-USDT-SWAP','abc123','buy',D('1'))
    def test_header(self):
        r=build_demo_request(self.order); self.assertEqual(r['headers'],{'x-simulated-trading':'1'}); self.assertEqual(r['body']['tdMode'],'isolated')
    def test_reject_spot(self):
        with self.assertRaises(ValueError): build_demo_request(replace(self.order,instrument='BTC-USDT'))
    def test_reject_bad_size(self):
        with self.assertRaises(ValueError): build_demo_request(replace(self.order,size=D('NaN')))
    def test_limit(self):
        self.assertEqual(build_demo_request(replace(self.order,order_type='limit',price=D('123.45')))['body']['px'],'123.45')
        with self.assertRaises(ValueError): build_demo_request(replace(self.order,order_type='limit'))
    def test_ack(self):
        self.assertEqual(parse_ack({'code':'0','data':[{'sCode':'0','clOrdId':'abc123','ordId':'1'}]},'abc123')['status'],'acknowledged_not_filled')
    def test_reject_ack(self):
        for r in ({'code':'1'}, {'code':'0','data':[]}, {'code':'0','data':[{'sCode':'0','clOrdId':'other','ordId':'1'}]}, {'code':'0','data':[{'sCode':'1','clOrdId':'abc123','ordId':'1'}]}):
            with self.assertRaises(ValueError): parse_ack(r,'abc123')

    def test_signed_read_only_request(self):
        from demo_adapter import read_request
        import base64,hmac,hashlib
        timestamp='2026-12-10T17:00:00.000Z'
        path='/api/v5/account/balance'
        r=read_request(path,'test-key','test-secret','test-pass',timestamp)
        headers={k.lower():v for k,v in r.header_items()}
        expected=base64.b64encode(hmac.new(b'test-secret',(timestamp+'GET'+path).encode(),hashlib.sha256).digest()).decode()
        self.assertEqual(headers['ok-access-sign'],expected)
        self.assertEqual(headers['x-simulated-trading'],'1')
        self.assertEqual(r.get_method(),'GET')
        for bad in ('/api/v5/trade/order','/api/v5/account/balance?ccy=USDT'):
            with self.assertRaises(ValueError): read_request(bad,'k','s','p',timestamp)
        with self.assertRaises(ValueError): read_request(path,'k','s','p',timestamp,'https://example.com')
    def test_demo_read_observation_is_not_execution_or_reconciliation(self):
        from demo_adapter import read_demo_account
        from io import BytesIO
        import json
        class Transport:
            def open(self,req,timeout):
                data={'/api/v5/account/config':[{'posMode':'net_mode','acctLv':'2'}],'/api/v5/account/balance':[{'totalEq':'100'}],'/api/v5/account/positions':[],'/api/v5/trade/orders-pending':[]}
                self_req=req.full_url.split('openapi.okx.com')[1]
                return BytesIO(json.dumps({'code':'0','data':data[self_req]}).encode())
        r=read_demo_account('key','secret','pass',opener=Transport())
        self.assertEqual(r['total_equity_usd'],'100')
        self.assertTrue(r['read_connected'])
        self.assertFalse(r['execution_available'])
        self.assertFalse(r['reconciled'])
        self.assertFalse(r['live_trading'])
