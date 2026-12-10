import unittest
from threading import Event
from okx_ws_protocol import Session
from okx_ws_transport import observe_once
from okx_credentials import Credentials
import json

class Ledger:
    def entries(self):return []
class Supervisor:
    def __init__(self):self.reasons=[]
    def latch(self,r):self.reasons.append(r)
class Clock:
    def timestamp(self):return "2026-01-01T00:00:00.000Z"
class Rest:
    host="openapi.okx.com"
    clock=Clock()
    def __init__(self,c):self.credentials=c;self.synced=False
    def sync(self):self.synced=True
class Socket:
    def __init__(self,messages,stop):self.messages=iter(messages);self.sent=[];self.stop=stop
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def send(self,m):self.sent.append(m)
    def recv(self,timeout):
        try:return json.dumps(next(self.messages))
        except StopIteration:self.stop.set();raise TimeoutError()

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.creds=Credentials("key","secret","pass");self.rest=Rest(self.creds)
        self.s=Session("wspap.okx.com",Ledger());self.sup=Supervisor();self.stop=Event()
    def test_observe_only(self):
        args=[{"channel":"orders","instType":"ANY"},{"channel":"positions","instType":"ANY"},{"channel":"account"}]
        msgs=[{"event":"login","code":"0"}]+[{"event":"subscribe","arg":a} for a in args]+[{"event":"channel-conn-count","channel":"orders","connCount":"1"}]
        socket=Socket(msgs,self.stop)
        r=observe_once(self.s,self.rest,self.creds,self.sup,self.stop,connector=lambda u:socket)
        self.assertTrue(self.rest.synced)
        self.assertEqual([json.loads(m)["op"] for m in socket.sent],["login","subscribe"])
        self.assertEqual(r["last_observation"]["state"],"observing_unreconciled")
        self.assertFalse(r["trading_enabled"]);self.assertEqual(self.s.state,"disconnected")
    def test_region_mismatch(self):
        self.rest.host="us.okx.com"
        with self.assertRaises(ValueError):observe_once(self.s,self.rest,self.creds,self.sup,self.stop)
    def test_connection_fault(self):
        def fail(url):raise OSError("sensitive")
        r=observe_once(self.s,self.rest,self.creds,self.sup,self.stop,connector=fail)
        self.assertEqual(r["reason"],"stream_fault:OSError")
        self.assertNotIn("sensitive",str(r))
    def test_exchange_limit(self):
        socket=Socket([{"event":"login","code":"0"},{"event":"channel-conn-count-error"}],self.stop)
        r=observe_once(self.s,self.rest,self.creds,self.sup,self.stop,connector=lambda u:socket)
        self.assertEqual(r["reason"],"stream_fault:ValueError")
