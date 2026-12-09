import unittest,tempfile,json
from pathlib import Path
from paper_console import Console
from paper_settings import stage,archive_snapshot
class Archive:
    def __init__(self): self.events=[]
    def record(self,k,p): self.events.append((k,p)); return 'a'*64
class SettingsTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.p=Path(t.name); self.c=json.loads(Path('paper_config.example.json').read_text()); self.c['specifications_verified']=True; f=self.p/'config'; f.write_text(json.dumps(self.c)); self.console=Console(f,self.p/'state'); self.a=Archive()
    def test_stage(self):
        p=stage(self.console,self.c,self.p,self.a); self.assertFalse(json.loads(p.read_text())['specifications_verified']); self.assertTrue(self.console.config['specifications_verified']); self.assertEqual(self.a.events[0][0],'configuration_staged')
    def test_running(self):
        self.console.action('start'); self.assertRaises(ValueError,stage,self.console,self.c,self.p,self.a); self.assertFalse(self.a.events)
    def test_invalid(self):
        self.c['mode']='live'; self.assertRaises(ValueError,stage,self.console,self.c,self.p,self.a)
    def test_snapshot(self):
        archive_snapshot(self.console,self.a); self.assertEqual(self.a.events[0][1]['mode'],'offline_paper')
