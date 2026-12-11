"""Research UI shell. No trading endpoints or credentials."""
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import os
import json
import subprocess
import sys
import threading
import socket
import ipaddress
from urllib.request import Request as URLRequest, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from strategy_catalog import catalog
from combinations import Combination, save, list_saved
from experiments import Experiment, save_experiment, experiments
from portfolios import Portfolio, save_portfolio, portfolios
from terminal import snapshot
from monitor import monitor,engine_observation
from research_jobs import enqueue, jobs, cancel, retry, events
from result_analysis import comparison
from portfolio_analysis import analyze
from evaluation_jobs import enqueue_evaluation
from operational_reports import export_csv,shortlist
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import Literal

ROOT = Path(__file__).resolve().parent
launch_lock=threading.Lock()
managed_process=None
app = FastAPI(title="OKX-trader UI", docs_url=None, redoc_url=None, openapi_url=None)

@app.get("/api/health")
def health():
    return {"status": "ok", "component": "ui", "trading_enabled": False}

@app.get("/api/status")
def status(request:Request):
    bridge,probe=monitor_bridge(request)
    # A running UI is not evidence that an independent worker is healthy.
    observation=engine_observation(snapshot(),bridge,probe)
    return {
        "ui": {"state": "ok"},
        "engine": observation,
        "exchange": {"state": observation["market"]["state"] if observation["market"] else "unknown"},
        "data": {"state": "unknown"},
        "trading_enabled": False,
        "mode": "research",
        "version": os.getenv("OKX_UI_VERSION", "0.1.15"),
    }

@app.get("/api/strategies")
def list_strategies():
    return catalog()

@app.get("/api/combinations")
def combinations():
    return list_saved()

@app.post("/api/combinations", status_code=201)
def create_combination(config: Combination):
    return save(config)

@app.get("/api/experiments")
def list_experiments():
    return experiments()

@app.post("/api/experiments", status_code=201)
def create_experiment(plan: Experiment):
    try:
        return save_experiment(plan)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/api/portfolios")
def list_portfolios():
    return portfolios()

@app.post("/api/portfolios", status_code=201)
def create_portfolio(plan: Portfolio):
    try:
        return save_portfolio(plan)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/api/terminal")
def terminal():
    return snapshot()

@app.get("/api/monitor")
def monitoring(request:Request):
    bridge,probe=monitor_bridge(request)
    return monitor(bridge,probe)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def paper_bridge(action=None,payload=None):
    token=os.getenv("OKX_PAPER_BRIDGE_TOKEN")
    if not token or len(token)<32: raise HTTPException(503,"Paper bridge not configured")
    try:
        port=int(os.getenv("OKX_PAPER_BRIDGE_PORT","8765"))
        if not 1<=port<=65535: raise ValueError("port")
        endpoint="http://127.0.0.1:"+str(port)+"/bridge/"+(action or "status")
        req=URLRequest(endpoint,data=json.dumps(payload).encode() if payload is not None else b"" if action else None,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},method="POST" if action else "GET")
        with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=5) as response:
            raw=response.read(4097)
        if len(raw)>4096: raise ValueError("response size")
        result=json.loads(raw)
        if result.get("mode")!="offline_paper" or result.get("live_trading") is not False or any(type(result.get(k)) is not bool for k in ("paused","halted")):
            raise ValueError("unsafe response")
        return result
    except HTTPError as exc:
        if exc.code==409: raise HTTPException(409,"Paper command rejected") from None
        raise HTTPException(503,"Paper state unconfirmed") from None
    except (OSError,ValueError,TypeError,AttributeError):
        raise HTTPException(503,"Paper state unconfirmed") from None

def launch_paper():
    """Opt-in native deployment only. Paths come from operator environment, never HTTP."""
    global managed_process
    with launch_lock:
        if os.getenv("OKX_PAPER_MANAGED")!="1" or len(os.getenv("OKX_PAPER_BRIDGE_TOKEN",""))<32:
            raise HTTPException(503,"Managed paper launch not configured")
        if managed_process is not None and managed_process.poll() is None:
            raise HTTPException(409,"Managed process already running")
        try:
            port=int(os.getenv("OKX_PAPER_BRIDGE_PORT","8765"))
            if not 1<=port<=65535: raise ValueError("port")
            with socket.socket() as sock:
                sock.settimeout(.5)
                if sock.connect_ex(("127.0.0.1",port))==0:
                    raise HTTPException(409,"Paper port already occupied")
            root=ROOT.parent
            script=root/"paper_dashboard.py"
            config=Path(os.environ["OKX_PAPER_CONFIG"]).resolve(strict=True)
            directory=Path(os.environ["OKX_PAPER_READ_DIR"]).resolve(strict=True)
            if not script.is_file() or not config.is_file() or not directory.is_dir():
                raise ValueError("invalid native deployment")
            with (directory/"engine.log").open("ab") as log:
                managed_process=subprocess.Popen([sys.executable,str(script),"--config",str(config),"--directory",str(directory),"--port",str(port)],cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
            return {"mode":"offline_paper","launch_requested":True,"available":False,"live_trading":False}
        except (OSError,ValueError,KeyError):
            raise HTTPException(503,"Paper launch not confirmed") from None

def local_peer(request):
    try:
        return request.client is not None and ipaddress.ip_address(request.client.host).is_loopback
    except (ValueError,TypeError):
        return False

def local_observation(request):
    host=request.headers.get("host","")
    return local_peer(request) and host.split(":")[0] in ("127.0.0.1","localhost") and request.headers.get("sec-fetch-site") in (None,"same-origin","none")

def monitor_bridge(request):
    # The monitoring route remains read-only. Never forward a remote request to
    # the authenticated local control bridge, and never expose its token.
    if not local_observation(request): return None,"local_only"
    if len(os.getenv("OKX_PAPER_BRIDGE_TOKEN",""))<32: return None,"not_configured"
    try: return paper_bridge(),"responding"
    except HTTPException: return None,"bridge_unconfirmed"

@app.get("/api/engine/demo/account")
def demo_account(request:Request):
    host=request.headers.get("host","")
    if not local_peer(request) or host.split(":")[0] not in ("127.0.0.1","localhost") or request.headers.get("x-paper-control")!="1" or request.headers.get("sec-fetch-site") not in (None,"same-origin"):
        raise HTTPException(403,"Local demo observation required")
    from demo_adapter import read_demo_account
    if os.getenv("OKX_DEMO_READ_ENABLED")!="1":
        raise HTTPException(503,"Demo account reading not configured")
    try:
        result=read_demo_account(os.environ["OKX_DEMO_API_KEY"],os.environ["OKX_DEMO_API_SECRET"],os.environ["OKX_DEMO_API_PASSPHRASE"],os.getenv("OKX_DEMO_API_BASE","https://openapi.okx.com"))
        from fastapi.responses import JSONResponse
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except (KeyError,ValueError,RuntimeError,ArithmeticError):
        raise HTTPException(503,"Demo account observation unavailable") from None

@app.get("/api/engine/{mode}/control")
def engine_control_status(mode:Literal["paper","demo","live"],request:Request):
    if mode!="paper": return {"mode":mode,"available":False,"reason":"execution_adapter_not_integrated","paused":None,"halted":None,"live_trading":False}
    if not local_observation(request): raise HTTPException(403,"Local paper observation required")
    try: return {**paper_bridge(),"available":True,"launch_supported":False}
    except HTTPException as exc:
        if exc.status_code!=503: raise
        return {"mode":"offline_paper","available":False,"paused":None,"halted":None,"live_trading":False,"launch_supported":os.getenv("OKX_PAPER_MANAGED")=="1"}

@app.post("/api/engine/{mode}/control/{action}")
def engine_control(mode:Literal["paper","demo","live"],action:Literal["start","pause","emergency","apply","shutdown","launch"],request:Request):
    if mode!="paper": raise HTTPException(409,"Execution adapter not integrated")
    return paper_control(action,request)

@app.get("/api/paper/control")
def paper_control_status(request:Request):
    if not local_observation(request): raise HTTPException(403,"Local paper observation required")
    return paper_bridge()

@app.post("/api/paper/control/{action}")
def paper_control(action:Literal["start","pause","emergency","apply","shutdown","launch"],request:Request):
    # No cross-origin or remote control; native loopback deployment only.
    host=request.headers.get("host","")
    if not local_peer(request) or host.split(":")[0] not in ("127.0.0.1","localhost") or request.headers.get("origin")!="http://"+host or request.headers.get("x-paper-control")!="1" or request.headers.get("sec-fetch-site") not in (None,"same-origin"):
        raise HTTPException(403,"Local same-origin control required")
    if action=="launch": return launch_paper()
    if action=="apply":
        try: saved=load_trading_config()
        except (ValueError,TypeError,KeyError,OSError) as exc:
            raise HTTPException(409,"Saved configuration invalid") from exc
        if not saved["allocation_complete"] or saved["draft"]["mode"]!="paper": raise HTTPException(409,"Complete saved paper configuration required")
        if request.headers.get("x-config-revision")!=str(saved["draft"]["revision"]):
            raise HTTPException(409,"Saved revision changed; reload before applying")
        return paper_bridge(action,saved["draft"])
    return paper_bridge(action)

@app.get("/api/jobs")
def research_jobs():
    return jobs()

@app.post("/api/experiments/{experiment_id}/run",status_code=202)
def run_experiment(experiment_id:str):
    try:
        return enqueue(experiment_id)
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
        raise HTTPException(status_code=422,detail=str(exc) if isinstance(exc,ValueError) else "Invalid scenario inputs") from exc

@app.post("/api/jobs/{ident}/cancel")
def cancel_job(ident:str):
    try:return cancel(ident)
    except ValueError as exc:raise HTTPException(409,str(exc)) from exc

@app.post("/api/jobs/{ident}/retry",status_code=202)
def retry_job(ident:str):
    try:return retry(ident)
    except (ValueError,OSError) as exc:raise HTTPException(409,"Cannot retry job") from exc

@app.get("/api/jobs/{ident}/events")
def job_events(ident:str):
    return events(ident)

@app.get("/api/results/comparison")
def compare_results():
    return comparison()

class OptimizationRequest(BaseModel):
    job_ids:list[str]=Field(min_length=2,max_length=16)
    method:Literal["equal","risk_parity","minimum_variance","maximum_sharpe"]
    cap:float=Field(gt=0,le=1,allow_inf_nan=False)
    reserve:float=Field(ge=0,le=.5,allow_inf_nan=False)

@app.post("/api/portfolios/optimize")
def optimize_portfolio(p:OptimizationRequest):
    try:return analyze(p.job_ids,p.method,p.cap,p.reserve)
    except (ValueError,KeyError,OSError,ArithmeticError) as exc:raise HTTPException(422,"Invalid or incompatible validation results: "+str(exc)) from exc

class EvaluationRequest(BaseModel):
    kind:Literal["stress","holdout"]
    scenario:str="baseline"

@app.post("/api/jobs/{ident}/evaluate",status_code=202)
def evaluate_job(ident:str,p:EvaluationRequest):
    try:return enqueue_evaluation(ident,p.kind,p.scenario)
    except (ValueError,KeyError,OSError,ArithmeticError) as exc:raise HTTPException(422,"Evaluation rejected") from exc

@app.get("/api/results/export.csv")
def csv_results():
    return Response(export_csv(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=validation-results.csv"})

@app.get("/api/results/shortlist")
def validation_shortlist():
    return shortlist()

from trading_config import Draft,load as load_trading_config,save as save_trading_config

@app.get("/api/trading/config")
def trading_config():
    return load_trading_config()

@app.post("/api/trading/config")
def store_trading_config(draft:Draft):
    try:return save_trading_config(draft)
    except ValueError as exc:raise HTTPException(409,str(exc)) from exc

DIST = ROOT / "dist"
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    @app.get("/")
    def index():
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-store"})
