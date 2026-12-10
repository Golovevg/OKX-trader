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

 def test_shared_checkpoint_keeps_base_and_restores_legacy_config(self):
  before=self.f.read_bytes()
  self.cfg['max_positions']=4
  self.m.apply(self.cfg)
  self.assertEqual(self.f.read_bytes(),before)
  restored=Console(self.f,self.c.settings_path.parent)
  self.assertEqual(restored.runtime.max_positions,4)
  self.assertIsNone(restored.applied_revision)
 def test_legacy_config_cannot_override_ui_revision(self):
  self.c.applied_revision=1
  with self.assertRaises(ValueError): self.m.apply(self.cfg)
 def test_legacy_config_cannot_clear_emergency_halt(self):
  self.c.action('emergency')
  with self.assertRaises(ValueError): self.m.apply(self.cfg)

 def test_legacy_apply_during_poll_preserves_cycle(self):
  old=self.c.cycle
  self.cfg['max_positions']=4
  with old.poll_lock:
   with self.assertRaisesRegex(ValueError,'market polling'):
    self.m.apply(self.cfg)
  self.assertIs(self.c.cycle,old)
  self.assertFalse(self.c.settings_path.exists())
  self.assertEqual(self.c.runtime.max_positions,10)

 def test_emergency_during_configuration_network_or_archive(self):
  from threading import Event,Thread
  from unittest.mock import patch
  for stage in ('network','archive'):
   with self.subTest(stage=stage):
    self.setUp()
    entered=Event(); release=Event(); completed=Event(); errors=[]
    old=self.c.cycle
    original=self.m.get if stage=='network' else self.a.record
    def blocked(*args):
     entered.set()
     if not release.wait(5): raise RuntimeError('timeout')
     return original(*args)
    def apply():
     try: self.m.apply(self.cfg)
     except Exception as exc: errors.append(exc)
    target=self.m if stage=='network' else self.a
    with patch.object(target,'get' if stage=='network' else 'record',side_effect=blocked):
     worker=Thread(target=apply,daemon=True); worker.start()
     try:
      self.assertTrue(entered.wait(2))
      def emergency():
       self.c.action('emergency'); completed.set()
      control=Thread(target=emergency,daemon=True); control.start()
      self.assertTrue(completed.wait(2))
     finally:
      release.set(); worker.join(6)
     self.assertFalse(worker.is_alive())
     self.assertTrue(errors and isinstance(errors[0],ValueError))
     self.assertIs(self.c.cycle,old)
     self.assertFalse(self.c.settings_path.exists())
     self.assertTrue(self.c.runtime.risk.halted)
 def test_retired_cycle_cannot_poll(self):
  from unittest.mock import patch
  old=self.c.cycle
  self.m.apply(self.cfg)
  self.assertTrue(old.retired)
  with patch.object(old,'get') as get:
   self.assertIsNone(old.step())
   get.assert_not_called()
