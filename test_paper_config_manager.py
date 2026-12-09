import unittest,tempfile,json
from pathlib import Path
from paper_console import Console
from paper_config_manager import ConfigManager
from test_paper_settings import Archive
class ConfigManagerTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); p=Path(t.name); self.f=p/'config'; self.cfg=json.loads(Path('paper_config.example.json').read_text()); self.cfg['specifications_verified']=True; self.f.write_text(json.dumps(self.cfg)); self.c=Console(self.f,p/'state'); self.a=Archive()
  def get(path,args):
   i=args['instId']; return [dict(instId=i,instType='SWAP',ctType='linear',settleCcy='USDT',ctValCcy=i.split('-')[0],state='live',lotSz='1',minSz='1',ctVal='.01')]
  self.m=ConfigManager(self.c,self.f,self.a,get)
 def test_apply_rollback(self):
  r=self.c.runtime; self.cfg['max_positions']=4; k=self.m.apply(self.cfg); self.assertIs(r,self.c.runtime); self.assertEqual(r.max_positions,4); self.m.rollback(k); self.assertEqual(r.max_positions,10); self.assertTrue(self.c.gate.paused)
 def test_running(self):
  self.c.action('start'); self.assertRaises(ValueError,self.m.apply,self.cfg)
 def test_live(self):
  self.cfg['mode']='live'; self.assertRaises(ValueError,self.m.apply,self.cfg)
