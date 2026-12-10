"""Offline export of a strictly bounded research slice from an OKX CSV archive."""
import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from decimal import Decimal
from okx_data import FIELDS, BARS, validate
from okx_reference import timestamp

def export_slice(archive, instrument, start, end, output):
    if not re.fullmatch(r"(BTC|ETH|SOL|BNB|XRP|DOT|LINK)-USDT(-SWAP)?",instrument):
        raise ValueError("Invalid instrument")
    step=BARS["5m"]
    if not start<end or start%step or end%step:raise ValueError("Invalid slice range")
    root=Path(archive).resolve()
    src=(root/(instrument+"_5m.csv")).resolve()
    dest=Path(output).resolve()
    if not src.is_relative_to(root) or dest==src or dest.is_relative_to(root):
        raise ValueError("Unsafe export path")
    dest.parent.mkdir(parents=True,exist_ok=True)
    # Archive is read-only. Never pass holdout candles into the research engine.
    rows=[]; previous=None
    with src.open(newline="",encoding="utf-8") as f:
        reader=csv.reader(f)
        if next(reader,None)!=FIELDS:raise ValueError("Invalid archive header")
        for r in reader:
            if len(r)!=9:raise ValueError("Invalid archive row")
            t=int(r[0])
            if previous is not None and t<=previous:raise ValueError("Unordered archive")
            previous=t
            if start<=t<end:
                if any(not Decimal(x).is_finite() for x in r[1:8]):raise ValueError("Nonfinite candle")
                rows.append(r)
    report=validate(rows,"5m",start,end)
    if not report["complete"]:raise ValueError("Incomplete requested history")
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",newline="",encoding="utf-8",dir=dest.parent,delete=False) as f:
            tmp=Path(f.name); w=csv.writer(f);w.writerow(FIELDS);w.writerows(rows)
        with tmp.open("rb") as f:sha=hashlib.file_digest(f,"sha256").hexdigest()
        os.replace(tmp,dest)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
    return {**report,"instrument":instrument,"start":start,"end":end,"sha256":sha,"source":"local_archive_unverified_exchange_provenance"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",required=True);p.add_argument("--instrument",required=True)
    p.add_argument("--start",required=True);p.add_argument("--end",required=True);p.add_argument("--out",required=True)
    a=p.parse_args()
    print(json.dumps(export_slice(a.archive,a.instrument,timestamp(a.start),timestamp(a.end),a.out)))

if __name__=="__main__":main()
