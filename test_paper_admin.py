import unittest,json,tempfile
from pathlib import Path
from paper_admin import Admin,admin_handler
from test_paper_settings import Archive
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen,Request
from urllib.error import HTTPError
class AdminTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); p=Path(t.name); f=p/'config'; c=json.loads(Path('paper_config.example.json').read_text()); c['specifications_verified']=True; f.write_text(json.dumps(c)); self.a=Archive(); self.c=Admin(f,p/'state',self.a)
 def test_gate(self):
  self.assertRaises(ValueError,self.c.action,'start'); self.c.db_ok=True; self.c.action('start'); self.assertFalse(self.c.gate.paused)
 def test_flush(self):
  self.c.pending=[('decision',{'index':1})]; self.c.flush(); self.assertEqual(self.a.events,[('decision',{'index':1})]); self.assertEqual(json.loads(self.c.journal.read_text()),[])
 def test_http(self):
  s=ThreadingHTTPServer(('127.0.0.1',0),admin_handler(self.c)); Thread(target=s.serve_forever,daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); u=f'http://127.0.0.1:{s.server_port}/settings'; self.assertIn(b'Rollback',urlopen(u).read()); self.assertRaises(HTTPError,urlopen,Request(u,data=b'token=wrong&action=apply'))
