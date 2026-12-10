"""Synthetic fixture for isolated browser CI; never use on production history."""
import csv
import json
import sys
from pathlib import Path
from datetime import datetime,timezone

def create(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    spec={"market":"margin","group":"crypto","leverage":"1","fee":"0.001","slippage":"0.001","lot_step":"0.001","min_lots":"0.001","base_per_lot":"1"}
    (root/"scenario.json").write_text(json.dumps({"instruments":{"BTC-USDT":{"spec":spec,"candles":"candles.csv","borrow_per_bar":"0.000001"}}}))
    start=int(datetime(2025,1,1,tzinfo=timezone.utc).timestamp()*1000)
    with (root/"candles.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["ts","open","high","low","close","vol","volCcy","volCcyQuote","confirm"])
        for i in range(864):w.writerow([start+i*300000,100,100,100,100,1,1,100,1])
    root.chmod(0o755)
    for p in root.iterdir():p.chmod(0o644)
if __name__=="__main__":create(sys.argv[1])
