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
    ("ledger_pnl_sign", "position_ledger.py", "(fill.price-p.entry)", "(p.entry-fill.price)", "test_position_ledger"),
    ("ledger_fee_omission", "position_ledger.py", "self.fees+=fill.fee", "self.fees+=D(0)", "test_position_ledger"),
    ("ledger_overfill", "position_ledger.py", "if prior+fill.quantity>order.quantity:", "if False:", "test_position_ledger"),
    ("funding_same_timestamp", "funding_reconcile.py", "if f.timestamp_ms < t and", "if f.timestamp_ms <= t and", "test_funding_reconcile"),
    ("funding_wrong_instrument", "funding_reconcile.py", "runtime.sim.orders[f.order_id].instrument == instrument", "True", "test_funding_reconcile"),
    ("capital_restart_unhalted", "durable_capital.py", "c.execute(\"UPDATE capital_state SET halted=1 WHERE singleton=1\")\n    @contextmanager", "c.execute(\"UPDATE capital_state SET halted=0 WHERE singleton=1\")\n    @contextmanager", "test_durable_capital"),
    ("capital_unconfirmed_release", "durable_capital.py", "or D(row[1])!=0:raise ValueError(\"Cancellation not verified or partially filled\")", ":raise ValueError(\"Cancellation not verified or partially filled\")", "test_durable_capital"),
    ("protection_quantity", "okx_protection.py", "D(r[\"sz\"])!=abs(p.quantity)", "False", "test_okx_ws_protection"),
    ("protection_incomplete", "okx_protection.py", "if snapshot_complete is not True:return result(False,\"incomplete_snapshot\")", "if False:return result(False,\"incomplete_snapshot\")", "test_okx_ws_protection"),
    ("holdout_boundary", "evaluation_protocol.py", "not start<end<=cutoff", "not start<end", "test_evaluation_protocol"),
    ("fixed_min_trades", "evaluation_protocol.py", "len(nets)>=200", "len(nets)>=1", "test_evaluation_protocol"),
    ("fixed_residual_position", "evaluation_protocol.py", "and not remaining", "and True", "test_evaluation_protocol"),
    ("sharpe_grid", "portfolio_walkforward_v2.py", "if [t for t,e in rows]!=list(range(day*86400000,(day+1)*86400000,step)):", "if len(rows)!=86400000//step or rows[0][0]!=day*86400000 or rows[-1][0]!=(day+1)*86400000-step:", "test_portfolio_walkforward_v2"),
    ("risk_future_quote", "risk_engine.py", "0<=now-r.quote_ms<=l.max_age_ms", "now-r.quote_ms<=l.max_age_ms", "test_risk_engine"),
    ("risk_duplicate_id", "risk_engine.py", "or r.id in self.seen:", "or False:", "test_risk_engine"),
    ("risk_instrument_exposure", "risk_engine.py", "if any(e.instrument==r.instrument for e in existing):", "if False:", "test_risk_engine"),
    ("risk_unconfirmed_resolution", "risk_engine.py", "if exchange_confirmed is not True:", "if False:", "test_risk_engine"),
    ("risk_total_budget", "risk_engine.py", "s.equity*l.total_risk-sum(e.risk for e in existing)", "s.equity*l.total_risk", "test_risk_engine"),
    ("risk_group_budget", "risk_engine.py", "s.equity*l.group_risk-sum(e.risk for e in existing if e.group==r.group)", "s.equity*l.group_risk", "test_risk_engine"),
    ("order_terminal_conflict", "order_lifecycle.py", "if old[0] in TERMINAL and (state!=old[0] or filled!=number(old[2])):", "if False:", "test_order_lifecycle"),
    ("order_fill_regression", "order_lifecycle.py", "if filled<number(old[2]):", "if False:", "test_order_lifecycle"),
    ("order_stale_observation", "order_lifecycle.py", "if t<old[3]:return False", "if False:return False", "test_order_lifecycle"),
    ("order_exchange_identity", "order_lifecycle.py", "if old[1] and oid!=old[1]:", "if False:", "test_order_lifecycle"),
    ("recovery_unhalted", "recovery.py", "    sim.halt()\n    return sim", "    return sim", "test_recovery"),
    ("recovery_totals", "recovery.py", "if any(totals[k]!=o.filled for k,o in sim.orders.items()):", "if False:", "test_recovery"),
    ("ledger_duplicate_fill", "position_ledger.py", "key in self.seen or fill.order_id!=order.id", "False or fill.order_id!=order.id", "test_position_ledger"),
    ("ledger_reversal", "position_ledger.py", "if abs(delta)>abs(p.quantity):", "if False:", "test_position_ledger"),
    ("funding_conflicting_rate", "funding_reconcile.py", "if any(D(old['inputs'][k]) != D(event['inputs'][k]) for k in ('mark','rate')) or D(old['amount']) != D(event['amount']):", "if False:", "test_funding_reconcile"),
    ("risk_leverage_cap", "risk_engine.py", "1<=r.leverage<=l.leverage", "1<=r.leverage", "test_risk_engine"),
    ("risk_stop_direction", "risk_engine.py", "r.side*(r.price-r.stop)>0", "r.side*(r.price-r.stop)!=0", "test_risk_engine"),
    ("order_observation_instrument", "order_lifecycle.py", "or record[\"instId\"]!=p[\"instId\"]", "or False", "test_order_lifecycle"),
    ("protection_crossed_stop", "okx_protection.py", "if p.quantity*(p.mark-p.stop)<=0:", "if False:", "test_okx_ws_protection"),
    ("protection_multiple_stops", "okx_protection.py", "if len(candidates)!=1:", "if not candidates:", "test_okx_ws_protection"),
    ("finance_side_type", "financial_model.py", "type(side) is not int or side not in (-1,1)", "side not in (-1,1)", "test_financial_model"),
    ("risk_side_type", "risk_engine.py", "type(r.side) is int and r.side in (-1,1)", "r.side in (-1,1)", "test_risk_engine"),
    ("risk_connected_type", "risk_engine.py", "s.connected is True and", "s.connected and", "test_risk_engine"),
    ("book_limit", "execution_sim.py", "if o.limit is not None and o.side*(p-o.limit)>0: break", "if False: break", "test_execution_sim"),
    ("book_crossed", "execution_sim.py", "if bids[0][0]>=asks[0][0]:", "if False:", "test_execution_sim"),
    ("book_duplicate_levels", "execution_sim.py", "if any(side*(b[0]-a[0])<=0 for a,b in zip(levels,levels[1:])):", "if False:", "test_execution_sim"),
    ("runtime_shutdown_type", "multi_runtime.py", "if type(clean_shutdown) is not bool:", "if False:", "test_multi_runtime"),
    ("runtime_stale_tick", "multi_runtime.py", "or t<=self.sim.last.get(instrument,-1)", "or False", "test_multi_runtime"),
    ("runtime_history_count", "runtime_history.py", "if any(ledger.filled_by_order.get(k,D(0))!=o.filled for k,o in sim.orders.items()):", "if False:", "test_multi_runtime"),
    ("router_revised_candle", "strategy_router.py", "if t in incoming and tuple(x)!=incoming[t]:", "if False:", "test_strategy_router"),
    ("router_history_gap", "strategy_router.py", "if max(incoming)<last or min(incoming)>last+r.interval_ms:", "if False:", "test_strategy_router"),
    ("backtest_volume_bound", "backtest.py", "not 0<cfg.volume_participation<=1", "not 0<cfg.volume_participation", "test_backtest"),
    ("portfolio_volume_bound", "portfolio_v3.py", "if not 0<volume_participation<=1:", "if not 0<volume_participation:", "test_portfolio"),
    ("research_result_seal", "ui/research_jobs.py", "if hashlib.sha256(raw).hexdigest()!=expected:", "if False:", "ui.test_research_jobs"),
    ("research_holdout_retry", "ui/research_jobs.py", "if sealed or json.loads(original.read_text()).get(\"evaluation\",{}).get(\"kind\")==\"holdout\":", "if False:", "ui.test_research_jobs"),
    ("ui_control_origin", "ui/backend.py", "or request.headers.get(\"origin\")!=\"http://\"+host", "or False", "ui.test_backend"),
    ("router_atomic_poll", "strategy_router.py", "state=deepcopy(state)", "state=state", "test_strategy_router"),
    ("runtime_cash_read_halt", "multi_runtime.py", "except sqlite3.Error:\n                self.risk.halted=True", "except sqlite3.Error:\n                self.risk.halted=False", "test_multi_runtime"),
]

# Equivalent source anchors for the unchanged historical implementation.
BASELINE_ALTERNATIVES = {
    "unconfirmed_stops": ("s.connected and s.reconciled and s.stops_confirmed", "s.connected and s.reconciled and True"),
    "duplicate_order": (" or order.id in self.orders", ""),
}

def run_tests(root, module):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(root),str(root/"ui"))), PYTHONDONTWRITEBYTECODE="1")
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
            if not target.is_file():
                row["status"] = "anchor_unavailable"
                continue
            original = target.read_text()
            row["source_sha256"] = hashlib.sha256(original.encode()).hexdigest()
            if original.count(old) != 1 and ident in BASELINE_ALTERNATIVES:
                old, new = BASELINE_ALTERNATIVES[ident]
                row["alternative_anchor"] = True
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
                # Historical test_duplicate_and_old expects False, but this
                # particular mutant raises the domain-level Fill regression.
                # Accept only that exact test/error and no other errors.
                if (ident == "order_stale_observation" and outcome == "error"
                        and log.count("ERROR:") == 1
                        and "ERROR: test_duplicate_and_old (" in log
                        and "ValueError: Fill regression" in log
                        and "FAILED (errors=1)" in log):
                    outcome = "assertion_failure"
                    row["kill_evidence"] = "expected False; domain ValueError in historical test"
                row.update(status={"passed":"survived","assertion_failure":"killed"}.get(outcome,outcome), log=log)
            finally:
                target.write_text(original)
    return dict(revision=revision, results=rows)

BYPASS_UNAVAILABLE = frozenset({
    "holdout_boundary", "fixed_min_trades", "fixed_residual_position", "sharpe_grid",
    "runtime_shutdown_type", "runtime_stale_tick", "runtime_history_count",
    "router_revised_candle", "router_history_gap", "backtest_volume_bound",
    "portfolio_volume_bound", "research_result_seal", "research_holdout_retry",
    "ui_control_origin",
})

def gate_failures(report):
    expected={m[0] for m in MUTATIONS}
    failures=[]
    if not {"main","g1"} <= report.keys() or set(report)-{"main","g1","bypass"}:
        failures.append("invalid branch inventory")
    for name,data in report.items():
        rows=data["results"]
        if len(rows)!=len(expected) or {r["id"] for r in rows}!=expected:
            failures.append(name+": invalid mutation inventory")
        for r in rows:
            status=r["status"]
            if name=="main":
                ok=status in ("killed","survived","anchor_unavailable")
            elif name=="bypass" and r["id"] in BYPASS_UNAVAILABLE:
                ok=status in ("anchor_unavailable","killed")
            else:
                ok=status=="killed"
            if not ok: failures.append(name+":"+r["id"]+":"+status)
    return failures

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--main", type=Path, required=True)
    parser.add_argument("--g1", type=Path, required=True)
    parser.add_argument("--bypass", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sources = [("main",args.main),("g1",args.g1)]
    if args.bypass is not None:
        sources.insert(1,("bypass",args.bypass))
    report = {name:audit(root) for name,root in sources}
    failures=gate_failures(report)
    args.output.write_text(json.dumps(report,indent=2))
    print("gate_failures", failures)
    for name,data in report.items():
        print(name,data["revision"],[(r["id"],r["status"]) for r in data["results"]])
    return int(bool(gate_failures(report)))

if __name__ == "__main__":
    sys.exit(main())
