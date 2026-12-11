"""Repeated offline profiles with raw samples and reproducibility metadata."""
import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

METRICS = ("wall_seconds", "cpu_seconds", "peak_rss_bytes", "write_bytes",
           "checkpoint_bytes", "persistent_bytes", "p95_checkpoint_ms")

def describe(values):
    if any(v is None for v in values):
        return None
    return dict(median=statistics.median(values), minimum=min(values),
                maximum=max(values), stdev=statistics.stdev(values) if len(values)>1 else 0)

def summarize(samples):
    if len(samples)<2:
        raise ValueError("At least two independent samples required")
    reference=samples[0]
    for item in samples:
        for key in ("trades","fills","checkpoints","result"):
            if item[key]!=reference[key]:
                raise ValueError("Workload or financial result mismatch: "+key)
    return {mode:{key:describe([x[key] for x in samples if x["mode"]==mode])
                  for key in METRICS}
            for mode in ("full","segmented")}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--trades",type=int,default=100)
    parser.add_argument("--quotes",type=int,default=3)
    parser.add_argument("--repeats",type=int,default=5)
    args=parser.parse_args()
    if args.repeats<2 or args.trades<1 or args.quotes<0:
        parser.error("invalid workload")
    root=Path(__file__).resolve().parent
    sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain"],cwd=root,text=True).strip():
        raise ValueError("Clean checkout required")
    environment=dict(commit=sha,os=platform.platform(),architecture=platform.machine(),
                     python=platform.python_version(),processor=platform.processor(),
                     logical_cpu=os.cpu_count())
    samples=[]
    for repeat in range(args.repeats):
        # Alternate order to reduce systematic warm-up/order bias.
        modes=("full","segmented") if repeat%2==0 else ("segmented","full")
        for mode in modes:
            command=[sys.executable,str(root/"benchmark_runtime.py"),"--mode",mode,
                     "--trades",str(args.trades),"--quotes",str(args.quotes)]
            item=json.loads(subprocess.check_output(command,cwd=root,text=True))
            if item["mode"]!=mode:
                raise ValueError("Unexpected benchmark mode")
            samples.append(item)
    print(json.dumps(dict(environment=environment,workload=vars(args),samples=samples,
                          statistics=summarize(samples)),indent=2,allow_nan=False))

if __name__=="__main__":
    main()
