import csv
import tempfile
import unittest
from pathlib import Path
from okx_data import FIELDS
from history_import import export_slice

class ImportTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.archive=self.root/"archive";self.archive.mkdir()
        self.src=self.archive/"BTC-USDT_5m.csv";self.out=self.root/"slice.csv"
    def write(self,indices):
        with self.src.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(FIELDS)
            for i in indices:w.writerow([i*300000,100,101,99,100,1,1,100,1])
    def test_slice(self):
        self.write(range(6))
        r=export_slice(self.archive,"BTC-USDT",300000,900000,self.out)
        self.assertEqual(r["rows"],2)
        with self.out.open() as f:self.assertEqual([int(x[0]) for x in list(csv.reader(f))[1:]],[300000,600000])
        self.assertEqual(len(r["sha256"]),64)
    def test_gap(self):
        self.write([0,2,3])
        with self.assertRaises(ValueError):export_slice(self.archive,"BTC-USDT",0,900000,self.out)
        self.assertFalse(self.out.exists())
    def test_archive_unchanged(self):
        self.write(range(4));before=self.src.read_bytes()
        with self.assertRaises(ValueError):export_slice(self.archive,"BTC-USDT",0,600000,self.src)
        self.assertEqual(self.src.read_bytes(),before)
