"""Read-only UI shell. No trading endpoints or credentials."""
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import os
from strategy_catalog import catalog

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="OKX-trader UI", docs_url=None, redoc_url=None, openapi_url=None)

@app.get("/api/health")
def health():
    return {"status": "ok", "component": "ui", "trading_enabled": False}

@app.get("/api/status")
def status():
    # A running UI is not evidence that an independent worker is healthy.
    return {
        "ui": {"state": "ok"},
        "engine": {"state": "unknown"},
        "exchange": {"state": "unknown"},
        "data": {"state": "unknown"},
        "trading_enabled": False,
        "mode": "research",
        "version": os.getenv("OKX_UI_VERSION", "0.1.1"),
    }

@app.get("/api/strategies")
def list_strategies():
    return catalog()

DIST = ROOT / "dist"
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    @app.get("/")
    def index():
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-store"})
