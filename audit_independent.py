"""Independent, deterministic offline differential acceptance probe.

Reference arithmetic uses Fraction and cash-flow identities, not engine imports.
The two checked-out engines execute in distinct isolated Python subprocesses.
No live or demo operations. This is a scoped test, not strategy qualification.
"""
import argparse
import json
import random
import platform
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

SEED = 20261211
BASELINE = "ec2fcb6321ffebbf1a76d9ec86fc3aa8f06e1cbb"
KNOWN_BASELINE = {"invalid_finance_side", "invalid_risk_side", "invalid_risk_flag"}

def fixtures():
    rng = random.Random(SEED)
    finance, ledger, risk = [], [], []
    for _ in range(64):
        side = rng.choice([-1, 1])
        q = rng.randint(1, 7) * side
        entry, mark = rng.randint(50, 200), rng.randint(50, 200)
        finance.append([q, entry, mark, rng.choice([1, 2, 4, 5]), rng.randint(1, 100)])
        n, m = rng.randint(1, 4), rng.randint(1, 4)
        prices = [rng.randint(50, 200) for _ in range(4)]
        ledger.append([[side, n, prices[0]], [side, m, prices[1]],
                       [-side, 1, prices[2]], [-side, n+m-1, prices[3]]])
        price = rng.randint(50, 200)
        risk.append([side, price, price-side*rng.randint(1, 15),
                     rng.randint(1000, 5000), rng.randint(10, 2000),
                     rng.randint(0, 25), rng.randint(0, 500)])
    return {"finance": finance, "ledger": ledger, "risk": risk}

def reference(data):
    out = {}
    for i, (q, entry, mark, lev, collateral) in enumerate(data["finance"]):
        pnl = q*(mark-entry)
        maint = F(abs(q)*mark*21, 1000)
        out[f"finance_{i}"] = {
            "funding": F(-q*mark, 1000),
            "fee": F(abs(q)*entry, 1000),
            "borrow": F(abs(q)*entry*6, 1000),
            "adverse": F((entry+1 if q>0 else entry-1)*(1000+(1 if q>0 else -1)*2), 1000),
            "margin": [pnl, F(abs(q)*mark, lev), maint, collateral+pnl, collateral+pnl<=maint],
        }
    for i, fills in enumerate(data["ledger"]):
        cash, quantity, outstanding_cost, fees = F(10000), F(0), F(0), F(0)
        states = []
        for side, size, price in fills:
            delta = side*size
            fee = F(size*price, 1000)
            cash -= delta*price+fee
            fees += fee
            if quantity*delta<0:
                outstanding_cost *= F(abs(quantity+delta), abs(quantity))
            else:
                outstanding_cost += delta*price
            quantity += delta
            mark = price+3
            equity = cash+quantity*mark
            margin = abs(quantity)*mark/4
            states.append({"quantity":quantity, "equity":equity, "fees":fees,
                           "realized":cash+outstanding_cost+fees-10000,
                           "unrealized":quantity*mark-outstanding_cost,
                           "margin":margin, "free_margin":equity-margin})
        out[f"ledger_{i}"] = states
    for i, (side, price, stop, equity, free, existing_risk, existing_notional) in enumerate(data["risk"]):
        # Exhaustive feasible lot-grid search, independent of engine's sizing formula.
        open_price = F(price*(1000+side*2),1000)
        close_price = F(stop*(1000-side*2),1000)
        loss = side*(open_price-close_price)+(open_price+close_price)/1000
        best = F(0)
        for k in range(1, 2001):
            qty = F(k,10)
            if (qty*loss>F(equity,200) or
                qty*loss+existing_risk>F(equity,50) or
                qty*loss+existing_risk>F(equity,100) or
                qty*open_price*F(501,1000)>free or
                qty*open_price+existing_notional>equity*3):
                break
            best = qty
        else:
            raise RuntimeError("reference search bound exhausted")
        out[f"risk_{i}"] = {"accepted":best>=F(1,10), "lots":best}
    out["execution"] = [[], [["a",2,100,F(1,5)]],
                        [["a",1,101,F(101,1000)],["b",1,99,F(99,1000)]], []]
    out["invalid_finance_side"] = True
    out["invalid_risk_side"] = True
    out["invalid_risk_flag"] = True
    # Independent cash settlement and aggregate portfolio bounds.
    out["multi_reserve"] = [5,5,0,5,5,0]
    out["margin_settle"] = [None,None]
    # Long: collateral 100.2; assets sold for 240, fee .24, debt 101.
    # Short: collateral 100.2; quote assets 300, buy 2.02 at 72, fee .14544.
    out["margin_settle"][0]=[F(0),F(101),F("138.76"),F(0),F("38.56"),True]
    out["margin_settle"][1]=[F("2.02"),F(0),F("154.41456"),F(0),F("54.21456"),True]
    out["book_depth"] = [["a",F(3),F(302,3),F(302,1000)],["b",F(1),F(101),F(101,1000)],["c",F(2),F(197,2),F(197,1000)]]
    out["checkpoint"] = [True,"cancelled",F(1),True,True,True]
    out["portfolio_pair"] = [F(101),F(1),F(0),F(0),{},[["A",F(1,20),F(1,2)],["B",F(1,20),F(1,2)]]]
    out["process_crash"] = [True,True,"cancelled",F(1),1]
    return out

def probe(root):
    # Imports are confined to the child process and the selected checkout.
    sys.path.insert(0,str(root))
    from decimal import Decimal as D
    from financial_model import funding,execution_cost,borrow_interest,adverse_price,margin
    from position_ledger import Ledger
    from execution_sim import Order,Fill,ExecutionSimulator
    from risk_engine import RiskEngine,Request,Snapshot,Exposure
    from dataclasses import replace
    data = json.load(sys.stdin)
    out = {}
    for i,(q,e,m,lev,c) in enumerate(data["finance"]):
        z=margin(D(q),D(e),D(m),D(lev),D(".02"),D(c),D(".001"))
        out[f"finance_{i}"]={"funding":funding(D(q),D(m),D(".001")),
            "fee":execution_cost(D(q),D(e),D(".001")),
            "borrow":borrow_interest(D(abs(q)*e),D(".001"),D(3),D(2)),
            "adverse":adverse_price(1 if q>0 else -1,D(e-1),D(e+1),D(".002")),
            "margin":[z.unrealized,z.initial,z.maintenance,z.equity,z.breached]}
    for i,fills in enumerate(data["ledger"]):
        ledger=Ledger(D(10000)); states=[]
        for j,(side,n,p) in enumerate(fills):
            o=Order(str(j),"BTC",side,D(n),2*j)
            ledger.apply(o,Fill(o.id,D(n),D(p),D(n*p)/1000,2*j+1))
            states.append({"quantity":ledger.positions["BTC"].quantity,
                           **ledger.account({"BTC":D(p+3)},{"BTC":D(4)})})
        out[f"ledger_{i}"]=states
    for i,(side,price,stop,equity,free,er,en) in enumerate(data["risk"]):
        s=Snapshot(D(equity),D(equity),D(free),100,True,True,True,
                   (Exposure("prior","ETH","g",D(er),D(en),D(0)),))
        r=Request("new","BTC","g",side,D(price),D(stop),D(".1"),D(".1"),D(1),D(2),D(".001"),D(".002"),100)
        d=RiskEngine().reserve(s,r,100)
        out[f"risk_{i}"]={"accepted":d.accepted,"lots":d.lots}
    sim=ExecutionSimulator(D(".001"),latency_ms=2)
    sim.submit(Order("a","BTC",1,D(3),0))
    sim.submit(Order("b","BTC",-1,D(2),0))
    rows=[]
    for t,bid,ask,size in [(1,99,100,2),(2,99,100,2),(3,99,101,2),(4,99,100,2)]:
        if t==4: sim.cancel("b")
        rows.append([[f.order_id,f.quantity,f.price,f.fee] for f in sim.tick("BTC",t,D(bid),D(ask),D(size))])
    out["execution"]=rows
    try: adverse_price(True,D(99),D(100),D(".001"))
    except ValueError: out["invalid_finance_side"]=True
    else: out["invalid_finance_side"]=False
    s=Snapshot(D(1000),D(1000),D(1000),100,True,True,True)
    r=Request("a","BTC","g",1,D(100),D(95),D(".1"),D(".1"),D(1),D(2),D(".001"),D(0),100)
    out["invalid_risk_side"]=not RiskEngine().reserve(s,replace(r,side=True),100).accepted
    out["invalid_risk_flag"]=not RiskEngine().reserve(replace(s,connected=1),r,100).accepted
    from margin_accounting import open_position
    from tempfile import TemporaryDirectory
    from recovery import save,restore
    from pathlib import Path
    eng=RiskEngine()
    snap=Snapshot(D(1000),D(1000),D(1000),100,True,True,True)
    out["multi_reserve"]=[]
    for i,group in enumerate(("a","a","a","b","b","c")):
        req=Request(str(i),str(i),group,1,D(10),D(9),D(1),D(1),D(1),D(2),D(0),D(0),100)
        out["multi_reserve"].append(str(eng.reserve(snap,req,100).lots))
    out["margin_settle"]=[]
    for side,price in ((1,120),(-1,72)):
        p=open_position(side,D(2),D(100),D(2),D(".001")).accrue(D(".01"),D(".01"))
        v=p.settle(D(price),D(".001"))
        out["margin_settle"].append([v[k] for k in ("base_repayment","quote_repayment","remaining_quote","shortfall","pnl","fully_repayable")])
    sim=ExecutionSimulator(D(".001"))
    for oid,side,size in (("a",1,3),("b",1,2),("c",-1,2)):
        sim.submit(Order(oid,"BTC",side,D(size),0))
    if hasattr(sim,"tick_book"):
        fills=sim.tick_book("BTC",1,[(D(99),D(1)),(D(98),D(1))],[(D(100),D(1)),(D(101),D(3))])
        out["book_depth"]=[[f.order_id,f.quantity,f.price,f.fee] for f in fills]
    else:
        out["book_depth"]="unsupported"
    sim=ExecutionSimulator(D(".001"))
    sim.submit(Order("x","BTC",1,D(2),0))
    sim.tick("BTC",1,D(99),D(100),D(1))
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"checkpoint.json"
        save(path,sim)
        save(path,sim)
        path.write_bytes(b"broken")
        restored,source=restore(path)
        v=[restored.halted,restored.orders["x"].status,restored.orders["x"].filled,source==path.with_name(path.name+".bak")]
        try: restored.submit(Order("new","BTC",1,D(1),2))
        except RuntimeError: v.append(True)
        else: v.append(False)
        source.write_bytes(b"broken")
        try: restore(path)
        except ValueError: v.append(True)
        else: v.append(False)
        out["checkpoint"]=v
    from portfolio_v3 import Instrument,Series,simulate_portfolio
    from strategies import Signal
    spec=Instrument("swap","g",D(".0001"),D(".0001"),D(1),D(0),D(0),D(3))
    def series(prices,side):
        rows=[[str(i*300000),str(p),str(D(p)+D(".1")),str(D(p)-D(".1")),str(p),"1","1","1","1"] for i,p in enumerate(prices)]
        return Series(spec,rows,{"fixed":[Signal(i*300000,side,10) for i in range(len(rows))]},[0]*len(rows))
    p=simulate_portfolio({"B":series([100,100,90],-1),"A":series([100,100,110],1)},"5m")
    out["portfolio_pair"]=[p["final"],sum(t["net"] for t in p["trades"]),p["fees"],p["carry"],p.get("unclosed_positions",{}),[[t["instrument"],t["quantity"],t["net"]] for t in p["trades"]]]
    # Kill a separate writer at the atomic replace boundary, after fsync of the
    # temporary new snapshot but before publishing it. Recovery must see old state.
    import signal,select
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"crash.json"
        child_code = """
import sys,time,os
from decimal import Decimal as D
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from execution_sim import ExecutionSimulator,Order
from recovery import save
path=Path(sys.argv[2])
sim=ExecutionSimulator(D('.001'))
sim.submit(Order('x','BTC',1,D(2),0))
sim.tick('BTC',1,D(99),D(100),D(1))
save(path,sim)
sim.tick('BTC',2,D(99),D(100),D(1))
original=os.replace
def barrier(src,dst):
    if Path(dst)==path:
        print('READY',flush=True)
        time.sleep(60)
    return original(src,dst)
os.replace=barrier
save(path,sim)
"""
        child=subprocess.Popen([sys.executable,"-I","-B","-u","-c",child_code,str(root),str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            if not select.select([child.stdout],[],[],15)[0] or child.stdout.readline().strip()!="READY":
                raise RuntimeError("crash barrier failed")
            child.kill()
            killed=child.wait(timeout=10)==-signal.SIGKILL
            recovered,source=restore(path)
            out["process_crash"]=[killed,source==path and recovered.halted,recovered.orders["x"].status,recovered.orders["x"].filled,len(recovered.fills)]
        finally:
            if child.poll() is None: child.kill();child.wait(timeout=10)
            child.stdout.close();child.stderr.close()
    print(json.dumps(out,default=str,sort_keys=True,allow_nan=False))

def equal(expected, actual):
    if isinstance(expected,bool):return type(actual) is bool and actual==expected
    if isinstance(expected,str):return actual==expected
    if isinstance(expected,dict):
        return isinstance(actual,dict) and expected.keys()==actual.keys() and all(equal(v,actual[k]) for k,v in expected.items())
    if isinstance(expected,list):
        return isinstance(actual,list) and len(expected)==len(actual) and all(equal(a,b) for a,b in zip(expected,actual))
    try:
        # Decimal engine arithmetic can round recurring fractions; never use float.
        a,b=F(expected),F(actual)
        return abs(a-b)<=max(F(1),abs(a))*F(1,10**22)
    except (ValueError,TypeError,ZeroDivisionError):return False

def run(root,data):
    root=root.resolve()
    sha=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    if subprocess.check_output(["git","-C",str(root),"status","--porcelain","--untracked-files=all"],text=True).strip():
        raise ValueError("dirty checkout: "+str(root))
    proc=subprocess.run([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--probe",str(root)],
                        input=json.dumps(data),text=True,capture_output=True,timeout=60,check=True)
    return sha,json.loads(proc.stdout)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--probe",type=Path)
    parser.add_argument("--main",type=Path)
    parser.add_argument("--g1",type=Path)
    parser.add_argument("--expect-g1",required=False)
    parser.add_argument("--bypass",type=Path)
    parser.add_argument("--expect-bypass")
    parser.add_argument("--output",type=Path,default=Path("independent-audit.json"))
    args=parser.parse_args()
    if args.probe:probe(args.probe);return
    if not args.main or not args.g1:parser.error("--main and --g1 required")
    data=fixtures(); expected=reference(data)
    report={"seed":SEED,"python":platform.python_version(),"cases":len(expected),"results":{}}
    sources=[("main",args.main),("g1",args.g1)]
    if args.bypass:
        if not args.expect_bypass:parser.error("--expect-bypass required")
        sources.insert(1,("bypass",args.bypass))
    observations={}
    for name,path in sources:
        sha,observed=run(path,data)
        observations[name]=observed
        if name=="main" and sha!=BASELINE:raise ValueError("unexpected baseline SHA")
        if name=="g1" and args.expect_g1 and sha!=args.expect_g1:raise ValueError("unexpected candidate SHA")
        if name=="bypass" and sha!=args.expect_bypass:raise ValueError("unexpected bypass SHA")
        failures=[k for k,v in expected.items() if k not in observed or not equal(v,observed[k])]
        unexpected=sorted(set(failures)-((KNOWN_BASELINE | ({"book_depth"} if observed.get("book_depth")=="unsupported" else set())) if name=="main" else set()))
        report["results"][name]={"sha":sha,"passed":len(expected)-len(failures),
            "failed":failures,"unexpected":unexpected,
            "details":{k:{"expected":expected[k],"actual":observed.get(k)} for k in failures}}
    if args.bypass:
        changed=sorted(k for k in expected if observations["main"].get(k)!=observations["bypass"].get(k))
        report["bypass_changed_observations"]=changed
        allowed=KNOWN_BASELINE|{"book_depth"}
        if set(changed)!=allowed:
            report["results"]["bypass"]["unexpected"].append("unexpected_bypass_change_set")
    args.output.write_text(json.dumps(report,indent=2,default=str,sort_keys=True)+"\n")
    print(args.output.read_text())
    if any(v["unexpected"] for v in report["results"].values()):raise SystemExit(1)

if __name__=="__main__":main()
