import unittest, tempfile, json
from pathlib import Path
from decimal import Decimal as D
from paper_dashboard import Dashboard, dashboard_handler
from risk_engine import Request
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen
from funding_reconcile import reconcile

class Integration(unittest.TestCase):
    def test_open_dashboard_funding_exit_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); c=json.loads(Path('paper_config.example.json').read_text()); c.update(capital='100',specifications_verified=True)
            f=p/'config'; f.write_text(json.dumps(c)); d=Dashboard(f,p/'state'); d.action('start'); r=d.runtime
            i='BTC-USDT-SWAP'; req=Request('entry',i,'crypto',1,D(100),D(95),D('.001'),D('.001'),D(1),D(1),D('.0005'),D(0),0)
            self.assertTrue(r.submit(req,D(110),0).accepted); r.tick(i,1,D(100),D(100),D(1))
            pos=d.snapshot()['positions'][i]; self.assertEqual(pos['entry'],D(100)); self.assertEqual(pos['entry_order_id'],'entry')
            with ThreadingHTTPServer(('127.0.0.1',0),dashboard_handler(d)) as server:
                thread=Thread(target=server.serve_forever,daemon=True); thread.start()
                try:
                    with urlopen(f'http://127.0.0.1:{server.server_port}/',timeout=3) as response:
                        self.assertEqual(response.status,200); self.assertIn(b'entry_order_id',response.read())
                finally: server.shutdown(); thread.join()
            q=pos['quantity']; before=r.account()['equity']; self.assertEqual(reconcile(r,i,[(2,D(100),D('.001'))],2),1); self.assertEqual(r.account()['equity'],before-q*D('.1'))
            d.action('emergency'); r.tick(i,3,D(100),D(100),D(1)); r.tick(i,4,D(100),D(100),D(1)); self.assertFalse(d.snapshot()['positions'])
            restored=Dashboard(f,p/'state'); self.assertTrue(restored.snapshot()['halted']); self.assertEqual(restored.runtime.account(),r.account()); self.assertEqual(reconcile(restored.runtime,i,[(2,D(100),D('.001'))],4),0)
