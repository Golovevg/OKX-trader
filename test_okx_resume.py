import tempfile, unittest
from pathlib import Path
from okx_resume import download

def row(t): return [str(t),'10','11','9','10','1','1','1','1']
class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.db=Path(self.tmp.name)/'x.db'
    def run_download(self,get,inst='BTC-USDT-SWAP'):
        return download(self.db,inst,'5m',0,900000,get,pause=0)
    def test_resume(self):
        def first(path,p):
            if p['after']=='900000':return [row(600000)]
            raise OSError('offline')
        with self.assertRaises(OSError): self.run_download(first)
        def second(path,p):
            self.assertEqual(p['after'],'600000');return [row(300000),row(0)]
        rows,r=self.run_download(second);self.assertTrue(r['complete']);self.assertEqual(len(rows),3)
        self.assertTrue(self.run_download(lambda *_: self.fail('unexpected request'))[1]['complete'])
    def test_fractional_timestamp_preserves_checkpoint(self):
        r=row(600000);r[0]=600000.5
        with self.assertRaises(ValueError):self.run_download(lambda *_:[r])
        def good(path,params):
            self.assertEqual(params['after'],'900000')
            return [row(600000),row(300000),row(0)]
        self.assertTrue(self.run_download(good)[1]['complete'])
    def test_identity(self):
        with self.assertRaises(RuntimeError): self.run_download(lambda *_:[])
        with self.assertRaises(ValueError): self.run_download(lambda *_:[], 'ETH-USDT-SWAP')
    def test_gap(self):
        self.assertFalse(self.run_download(lambda *_:[row(600000),row(0)])[1]['complete'])
    def test_stalled(self):
        with self.assertRaises(RuntimeError): self.run_download(lambda *_:[row(900000)])
    def test_conflict(self):
        r=row(600000);r[4]='11'
        with self.assertRaises(ValueError): self.run_download(lambda *_:[row(600000),r,row(0)])
    def test_unconfirmed(self):
        r=row(0);r[8]='0'
        with self.assertRaises(ValueError): self.run_download(lambda *_:[r])
    def test_mixed_cursor_page_preserves_transaction(self):
        import sqlite3
        def bad(path,params):
            if params['after']=='900000':return [row(600000)]
            return [row(600000),row(300000),row(0)]
        with self.assertRaisesRegex(ValueError,'outside requested cursor'):
            self.run_download(bad)
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute('SELECT cursor FROM state').fetchone()[0],600000)
            self.assertEqual(c.execute('SELECT ts FROM candles').fetchall(),[(600000,)])
        def good(path,params):
            self.assertEqual(params['after'],'600000')
            return [row(300000),row(0)]
        self.assertTrue(self.run_download(good)[1]['complete'])
