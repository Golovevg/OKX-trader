import csv,json,tempfile,unittest
from pathlib import Path
from research_cli import research
from okx_data import FIELDS
from test_strategies import rows

class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
        r=rows([100+i*.2 for i in range(80)])
        with (self.p/'data.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(FIELDS);w.writerows(r)
        from datetime import datetime,timezone
        def dt(t):return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()
        self.m={'mode':'scenario','start':dt(int(r[0][0])),'end':dt(int(r[-1][0])+300000),'holdout_start':dt(int(r[-1][0])+300000),'instruments':{'BTC-USDT':{'candles':'data.csv','borrow_per_bar':'0','spec':{'market':'margin','group':'crypto','lot_step':'0.001','min_lots':'0.001','base_per_lot':'1','fee':'0','slippage':'0','leverage':'1'}}},'candidates':[[{'bar':'5m','strategy':'momentum','params':{'lookback':2,'atr_n':2}}]],'settings':{'train':30,'test':20,'warmup':10}}
    def go(self):
        p=self.p/'manifest.json';p.write_text(json.dumps(self.m));return research(p,self.p/'result.json')
    def test_report(self):
        x=self.go();self.assertEqual(x['mode'],'scenario_only');self.assertEqual(len(x['inputs_sha256']),2);self.assertEqual(json.loads((self.p/'result.json').read_text())['result']['final'],'100')
    def test_holdout(self):
        self.m['holdout_start']=self.m['start'];self.assertRaises(ValueError,self.go)
    def test_invalid_mode(self):
        self.m['mode']='live';self.assertRaises(ValueError,self.go)
    def test_missing_candle(self):
        p=self.p/'data.csv';p.write_text('\n'.join(p.read_text().splitlines()[:-1]));self.assertRaises(ValueError,self.go)
    def test_funding_required(self):
        self.m['instruments']['BTC-USDT']['spec']['market']='swap';self.assertRaises(KeyError,self.go)
