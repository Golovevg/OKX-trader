"""G1-019: preregistered retrospective fixed-candidate cohort, no holdout access."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import subprocess
from decimal import Decimal as D
from pathlib import Path
from statistics import mean
from okx_data import FIELDS, BARS, validate, epoch_ms
from okx_reference import timestamp
from portfolio import Instrument
from portfolio_walkforward_v3 import History
from funding_alignment import align_funding
from risk_engine import Limits
from evaluation_protocol import evaluate, SCENARIOS

ROOT = Path(__file__).resolve().parent
PLAN = ROOT / "g1_019_plan.json"
DAY = 86400000
STEP = BARS["5m"]


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def finite(value):
    v = D(str(value))
    if not v.is_finite():
        raise ValueError("Nonfinite result or input")
    return v


def encoded(value):
    if isinstance(value, D):
        return str(value)
    raise TypeError(type(value).__name__)


def engine_evidence(revision):
    # Check every root production Python module against the accepted Git tree.
    names = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-tree", "--name-only", revision],
        text=True).splitlines()
    hashes = {}
    for name in names:
        if name.endswith(".py") and not name.startswith("test_"):
            expected = subprocess.check_output(
                ["git", "-C", str(ROOT), "show", revision + ":" + name])
            actual = (ROOT / name).read_bytes()
            if actual != expected:
                raise ValueError("Changed baseline module: " + name)
            hashes[name] = hashlib.sha256(actual).hexdigest()
    if not hashes or "evaluation_protocol.py" not in hashes:
        raise ValueError("Missing baseline evidence")
    return hashes


def load_inputs(manifest_path, plan, plan_digest):
    root = manifest_path.parent.resolve()
    data = read_json(manifest_path)
    if data["plan_sha256"] != plan_digest:
        raise ValueError("Plan hash mismatch")
    if set(data["instruments"]) != set(plan["instruments"]):
        raise ValueError("Instrument universe changed")
    start = timestamp(plan["archive_start"])
    end = timestamp(plan["evaluation_end"])
    hashes = {}
    def verified(ref):
        p = (root / ref["path"]).resolve()
        if not p.is_relative_to(root) or not ref.get("source"):
            raise ValueError("Unsafe path or missing provenance")
        digest = sha(p)
        if digest != ref["sha256"]:
            raise ValueError("Input hash mismatch: " + str(p))
        hashes[str(p)] = digest
        return p
    histories = {}
    for name in plan["instruments"]:
        item = data["instruments"][name]
        with verified(item["candles"]).open(newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            if next(reader, None) != FIELDS:
                raise ValueError("Unexpected candle header")
            rows = list(reader)
        if not validate(rows, "5m", start, end)["complete"]:
            raise ValueError("Incomplete retrospective grid")
        funding = read_json(verified(item["funding"]))
        calendar = read_json(verified(item["calendar"]))
        for obj in (funding, calendar):
            if obj["instrument"] != name or obj["start"] != start or obj["end"] != end:
                raise ValueError("Funding/calendar identity mismatch")
        if not calendar.get("source") or not calendar.get("expected_times"):
            raise ValueError("Missing explicit funding calendar")
        if item["funding"]["sha256"] == item["calendar"]["sha256"]:
            raise ValueError("Calendar must be separate evidence")
        carry = align_funding(rows, funding["records"], calendar["expected_times"], name)
        spec_record = read_json(verified(item["spec"]))
        if spec_record["instrument"] != name:
            raise ValueError("Specification instrument mismatch")
        if spec_record["coverage_start"] != start or spec_record["coverage_end"] != end:
            raise ValueError("Specification coverage mismatch")
        if spec_record["historical_status"] not in ("documented_constant", "scenario_only"):
            raise ValueError("Unsupported specification status")
        s = spec_record["spec"]
        vals = [finite(s[k]) for k in ("lot_step","min_lots","base_per_lot","fee","slippage","leverage")]
        if min(vals[:3]) <= 0 or not 0 <= vals[3] < 1 or not 0 <= vals[4] < 1 or not 1 <= vals[5] <= D(plan["limits"]["leverage"]):
            raise ValueError("Invalid scenario specification")
        maintenance = finite(s["maintenance_rate"])
        if not 0 < maintenance < 1 / vals[5]:
            raise ValueError("Invalid maintenance assumption")
        histories[name] = History(Instrument("swap","crypto",*vals,maintenance_rate=maintenance), rows, carry)
    return histories, hashes


def independent_metrics(result, start, end, initial, max_drawdown, criteria):
    """Independent arithmetic check, not an independent execution simulator."""
    initial = finite(initial)
    if initial <= 0 or start >= end or start % DAY or end % DAY:
        raise ValueError("Invalid evaluation bounds")
    curve = result["equity"]
    if len(curve) != (end-start)//STEP:
        raise ValueError("Incomplete equity series")
    peak = initial
    close_dd = D(0)
    daily = []
    previous = initial
    for i, (ts, raw) in enumerate(curve):
        if epoch_ms(ts) != start+i*STEP:
            raise ValueError("Invalid equity timestamp")
        e = finite(raw)
        peak = max(peak, e)
        close_dd = max(close_dd, 1-e/peak)
        if (ts+STEP) % DAY == 0:
            if previous > 0:
                daily.append(float(e/previous-1))
            previous = e
    final = finite(result["final"])
    if finite(curve[-1][1]) != final:
        raise ValueError("Equity endpoint mismatch")
    nets = []
    for t in result["trades"]:
        if not start <= epoch_ms(t["entry_ts"]) <= epoch_ms(t["exit_ts"]) < end:
            raise ValueError("Trade timestamp outside evaluation")
        nets.append(finite(t["net"]))
    gross_profit = sum((x for x in nets if x > 0), D(0))
    gross_loss = -sum((x for x in nets if x < 0), D(0))
    pf = gross_profit/gross_loss if gross_loss else None
    sharpe = None
    if len(daily) >= 2:
        avg = mean(daily)
        variance = math.fsum((x-avg)**2 for x in daily)/(len(daily)-1)
        if variance > 0:
            sharpe = avg/math.sqrt(variance)*math.sqrt(365)
    dd = finite(result["max_dd"])
    if dd + D("1e-22") < close_dd:
        raise ValueError("Reported drawdown smaller than close-based drawdown")
    residual = result["unclosed_positions"]
    if not isinstance(residual, dict) or type(result["halted"]) is not bool:
        raise ValueError("Invalid terminal state")
    net = sum(nets,D(0))
    if not residual and abs((final-initial)-net) > D("1e-18")*max(initial,abs(final),abs(net)):
        raise ValueError("Closed-trade cash reconciliation failed")
    qualified = (len(nets)>=criteria["min_trades"] and pf is not None
        and pf>=D(criteria["min_profit_factor"]) and sharpe is not None
        and math.isfinite(sharpe) and sharpe>=criteria["min_sharpe"]
        and not result["halted"] and not residual and 0<=dd<=max_drawdown
        and final>initial and net>0)
    if qualified != result["fixed_candidate_qualified"]:
        raise ValueError("Independent qualification mismatch")
    if len(nets) != result["fixed_candidate_trade_count"] or pf != result["fixed_candidate_profit_factor"]:
        raise ValueError("Independent trade metrics mismatch")
    if (sharpe is None) != (result["sharpe"] is None) or (sharpe is not None and not math.isclose(sharpe,result["sharpe"],rel_tol=1e-10,abs_tol=1e-10)):
        raise ValueError("Independent Sharpe mismatch")
    return dict(qualified_scenario=qualified,trade_count=len(nets),profit_factor=pf,
        sharpe=sharpe,close_drawdown=close_dd,engine_drawdown=dd,net=net,
        final=final,halted=result["halted"],unclosed_positions=residual)


def run(manifest_path, output, scenario):
    plan_digest=sha(PLAN)
    plan=read_json(PLAN)
    if plan["scope"] != "retrospective_validation_only" or scenario not in plan["scenarios"] or scenario not in SCENARIOS:
        raise ValueError("Not a permitted retrospective scenario")
    hashes=engine_evidence(plan["engine_revision"])
    manifest_path=Path(manifest_path).resolve()
    manifest_digest=sha(manifest_path)
    histories,inputs=load_inputs(manifest_path,plan,plan_digest)
    start=timestamp(plan["evaluation_start"])
    end=timestamp(plan["evaluation_end"])
    warmup=(start-timestamp(plan["archive_start"]))//STEP
    initial=D(plan["initial"])
    limits=Limits(**{k:int(v) if k=="max_age_ms" else D(v) for k,v in plan["limits"].items()})
    output=Path(output).resolve()
    if output.is_relative_to(manifest_path.parent):
        raise ValueError("Output must be outside input directory")
    output.mkdir(parents=True,exist_ok=False)
    reports=[]
    for c in plan["candidates"]:
        result=evaluate(histories,{(c["bar"],c["strategy"]):c["params"]},
            start=start,end=end,warmup=warmup,initial=initial,limits=limits,scenario=scenario)
        metrics=independent_metrics(result,start,end,initial,limits.drawdown,plan["criteria"])
        raw=output/(c["id"]+".json.gz")
        with gzip.open(raw,"xt",encoding="utf-8") as f:
            json.dump(result,f,default=encoded,allow_nan=False,separators=(",",":"))
        reports.append(dict(candidate=c,metrics=metrics,raw_sha256=sha(raw)))
    if sha(PLAN)!=plan_digest or sha(manifest_path)!=manifest_digest or any(sha(p)!=v for p,v in inputs.items()) or engine_evidence(plan["engine_revision"])!=hashes:
        raise ValueError("Inputs or code changed during evaluation")
    report=dict(scope="retrospective_scenario_only",final_holdout_consumed=False,
        historical_qualification=False,scenario=scenario,plan_sha256=plan_digest,
        manifest_sha256=manifest_digest,inputs_sha256=inputs,engine_sha256=hashes,
        harness_sha256=sha(__file__),results=reports,
        limitations=["Source declarations not independently authenticated","Constant contract specifications and costs conditional",
        "Funding price proxy bar open; volume proxy not actual L2","Engine drawdown includes intrabar stress; independent close drawdown is a lower bound",
        "No independent execution simulation; no final holdout evaluated"])
    (output/"report.json").write_text(json.dumps(report,default=encoded,allow_nan=False,indent=2),encoding="utf-8")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",required=True)
    p.add_argument("--out",required=True)
    p.add_argument("--scenario",choices=tuple(SCENARIOS),default="baseline")
    a=p.parse_args()
    run(a.manifest,a.out,a.scenario)
