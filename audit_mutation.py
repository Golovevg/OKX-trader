"""Targeted mutation audit: isolated copies, no production changes or exchange calls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

# Exact single replacements; absent/ambiguous anchors are explicitly reported.
MUTATIONS = [
    ("funding_sign", "financial_model.py", "return -check(quantity)", "return check(quantity)", "test_financial_model"),
    ("fee_sign", "financial_model.py", "return abs(check(quantity))*check(price,True)*check(fee_rate)", "return -abs(check(quantity))*check(price,True)*check(fee_rate)", "test_financial_model"),
    ("margin_pnl_sign", "financial_model.py", "pnl=quantity*(mark-entry)", "pnl=quantity*(entry-mark)", "test_financial_model"),
    ("drawdown_boundary", "risk_engine.py", "if s.equity<=s.peak*(1-self.limits.drawdown):", "if s.equity<s.peak*(1-self.limits.drawdown):", "test_risk_engine"),
    ("unconfirmed_stops", "risk_engine.py", "s.stops_confirmed is True", "True", "test_risk_engine"),
    ("lot_rounding", "risk_engine.py", "rounding=ROUND_FLOOR", "rounding='ROUND_CEILING'", "test_risk_engine"),
    ("pending_margin", "risk_engine.py", "free=s.free_margin-sum(e.margin for e in self.pending.values())", "free=s.free_margin", "test_risk_engine"),
    ("duplicate_order", "execution_sim.py", "if order.id in self.orders: raise ValueError('invalid order')", "if False: raise ValueError('invalid order')", "test_execution_sim"),
    ("shared_budget", "execution_sim.py", "available-=qty", "available-=D(0)", "test_execution_sim"),
    ("book_budget", "execution_sim.py", "level[1]-=take", "level[1]-=D(0)", "test_execution_sim"),
    ("checkpoint_digest", "recovery.py", "hashlib.sha256(canonical(s)).hexdigest()!=envelope['sha256']", "False", "test_recovery"),
]

def run_tests(root, module):
    env = dict(os.environ, PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", module],
                           cwd=root, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    # Only ordinary assertion failures count as killed; import/runtime errors
    # require review rather than inflating the mutation score.
    if p.returncode == 0:
        return "passed", p.stdout
    if "FAILED (failures=" in p.stdout and "errors=" not in p.stdout and "ERROR:" not in p.stdout:
        return "assertion_failure", p.stdout
    return "error", p.stdout

def audit(source):
    source = source.resolve()
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip():
        raise ValueError("dirty checkout")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/"source"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules", ".venv"))
        controls = {}
        for ident, path, old, new, module in MUTATIONS:
            row = dict(id=ident, path=path, module=module)
            rows.append(row)
            target = root/path
            original = target.read_text()
            row["source_sha256"] = hashlib.sha256(original.encode()).hexdigest()
            if original.count(old) != 1:
                row["status"] = "anchor_unavailable"
                continue
            if module not in controls:
                controls[module] = run_tests(root, module)
            if controls[module][0] != "passed":
                row.update(status="baseline_failed", log=controls[module][1])
                continue
            try:
                target.write_text(original.replace(old, new, 1))
                outcome, log = run_tests(root, module)
                row.update(status={"passed":"survived","assertion_failure":"killed"}.get(outcome,outcome), log=log)
            finally:
                target.write_text(original)
    return dict(revision=revision, results=rows)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--main", type=Path, required=True)
    parser.add_argument("--g1", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {name:audit(root) for name,root in (("main",args.main),("g1",args.g1))}
    args.output.write_text(json.dumps(report,indent=2))
    for name,data in report.items():
        print(name,data["revision"],[(r["id"],r["status"]) for r in data["results"]])
    # Pilot is diagnostic: survivors and noncomparable anchors are published.
    # Infrastructure/control failures are never accepted.
    return int(any(r["status"] in ("error","timeout","baseline_failed")
                   for data in report.values() for r in data["results"]))

if __name__ == "__main__":
    sys.exit(main())
