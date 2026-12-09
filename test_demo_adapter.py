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
