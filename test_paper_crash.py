"""Process-level crash recovery with the production Paper console/runtime."""
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal as D
from paper_console import Console
from risk_engine import Request

class PaperCrashTests(unittest.TestCase):
    def test_partial_position_survives_sigkill_and_protective_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cfg=json.loads(Path('paper_config.example.json').read_text())
            cfg['specifications_verified']=True
            cfg['capital']='10000'
            path=root/'config.json'
            path.write_text(json.dumps(cfg))
            state=root/'state'
            child=subprocess.Popen([sys.executable,'-u','-c',"""
import sys,time
from decimal import Decimal as D
from paper_console import Console,exclusive_state
from risk_engine import Request
with exclusive_state(sys.argv[2]):
    c=Console(sys.argv[1],sys.argv[2])
    c.action('start')
    r=c.runtime
    req=Request('crash-entry','BTC-USDT-SWAP','crypto',1,D(100),D(90),D(1),D(1),D(1),D(1),r.sim.fee,D(0),0)
    assert r.submit(req,D(120),0).accepted
    r.tick('BTC-USDT-SWAP',1,D(99),D(100),D(1))
    assert r.ledger.positions['BTC-USDT-SWAP'].quantity==1
    assert r.sim.orders['crash-entry'].status=='partial'
    print('READY',flush=True)
    time.sleep(60)
""",str(path),str(state)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertTrue(select.select([child.stdout],[],[],15)[0],'engine barrier timeout')
                line=child.stdout.readline().strip()
                self.assertEqual(line,'READY',child.stderr.read() if child.poll() is not None else line)
                child.send_signal(signal.SIGKILL)
                self.assertEqual(child.wait(timeout=10),-signal.SIGKILL)
            finally:
                if child.poll() is None: child.kill(); child.wait(timeout=10)
                child.stdout.close(); child.stderr.close()
            from paper_console import exclusive_state
            with exclusive_state(state):
                c=Console(path,state)
                r=c.runtime
                self.assertTrue(c.gate.paused)
                self.assertTrue(r.risk.halted)
                self.assertEqual(r.ledger.positions['BTC-USDT-SWAP'].quantity,D(1))
                self.assertEqual(r.sim.orders['crash-entry'].status,'cancelled')
                self.assertEqual(len(r.sim.fills),1)
                with self.assertRaises(ValueError): c.action('start')
                req=Request('new-entry','ETH-USDT-SWAP','crypto',1,D(100),D(90),D(1),D(1),D(1),D(1),r.sim.fee,D(0),2)
                self.assertFalse(r.submit(req,D(120),2).accepted)
                r.tick('BTC-USDT-SWAP',2,D(99),D(100),D(100))
                r.tick('BTC-USDT-SWAP',3,D(99),D(100),D(100))
                self.assertEqual(r.ledger.positions['BTC-USDT-SWAP'].quantity,D(0))
                self.assertEqual(len(r.sim.fills),2)
                self.assertTrue(r.risk.halted)
                r.persist()
            with exclusive_state(state):
                restored=Console(path,state)
                self.assertTrue(restored.runtime.risk.halted)
                self.assertEqual(len(restored.runtime.sim.fills),2)
                self.assertEqual(restored.runtime.ledger.positions['BTC-USDT-SWAP'].quantity,D(0))

    def test_sigkill_after_history_commit_before_snapshot_ignores_orphan_segment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cfg=json.loads(Path('paper_config.example.json').read_text())
            cfg['specifications_verified']=True
            cfg['capital']='10000'
            path=root/'config.json'
            path.write_text(json.dumps(cfg))
            state=root/'state'
            child=subprocess.Popen([sys.executable,'-u','-c',"""
import sys,time
from pathlib import Path
from decimal import Decimal as D
from unittest.mock import patch
from paper_console import Console,exclusive_state
from risk_engine import Request
from recovery import atomic_write
with exclusive_state(sys.argv[2]):
    c=Console(sys.argv[1],sys.argv[2]); c.action('start'); r=c.runtime
    req=Request('entry','BTC-USDT-SWAP','crypto',1,D(100),D(90),D(1),D(1),D(1),D(1),r.sim.fee,D(0),0)
    assert r.submit(req,D(120),0).accepted
    def before_snapshot(path,data):
        if Path(path)==r.path:
            print('READY',flush=True)
            time.sleep(60)
        return atomic_write(path,data)
    with patch('multi_runtime.atomic_write',side_effect=before_snapshot):
        r.tick('BTC-USDT-SWAP',1,D(99),D(100),D(1))
""",str(path),str(state)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertTrue(select.select([child.stdout],[],[],15)[0])
                line=child.stdout.readline().strip()
                self.assertEqual(line,'READY',child.stderr.read() if child.poll() is not None else line)
                child.kill(); self.assertEqual(child.wait(timeout=10),-signal.SIGKILL)
            finally:
                if child.poll() is None: child.kill(); child.wait(timeout=10)
                child.stdout.close(); child.stderr.close()
            restored=Console(path,state)
            self.assertTrue(restored.runtime.risk.halted)
            self.assertEqual(restored.runtime.sim.fills,[])
            self.assertEqual(restored.runtime.sim.orders['entry'].status,'cancelled')
            restored.runtime.persist()
            again=Console(path,state)
            self.assertEqual(again.runtime.sim.fills,[])
            self.assertTrue(again.runtime.risk.halted)
