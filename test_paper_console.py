import unittest,json,tempfile
from pathlib import Path
from paper_console import Console,load,handler
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen,Request
from urllib.error import HTTPError
class ConsoleTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.p=Path(t.name); self.c=json.loads(Path('paper_config.example.json').read_text()); self.c['specifications_verified']=True; self.f=self.p/'config'; self.f.write_text(json.dumps(self.c)); self.r=Console(self.f,self.p/'state')
 def test_controls(self):
  self.assertTrue(self.r.snapshot()['paused']); self.r.action('start'); self.assertFalse(self.r.snapshot()['paused']); self.r.action('pause'); self.r.action('emergency'); self.assertTrue(self.r.snapshot()['halted']); self.assertRaises(ValueError,self.r.action,'start')
 def test_config(self):
  self.c['mode']='live'; self.f.write_text(json.dumps(self.c)); self.assertRaises(ValueError,load,self.f)
 def test_http(self):
  s=ThreadingHTTPServer(('127.0.0.1',0),handler(self.r)); t=Thread(target=s.serve_forever,daemon=True); t.start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); u=f'http://127.0.0.1:{s.server_port}/'; self.assertIn(b'simulation only',urlopen(u).read()); self.assertRaises(HTTPError,urlopen,Request(u,data=b'token=wrong&action=start')); self.assertTrue(self.r.gate.paused)
