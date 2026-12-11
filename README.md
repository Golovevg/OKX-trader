# OKX-trader v0.2.2

Unified research and local paper-simulation stabilization candidate. Python 3.11+. Intended target: Intel Mac mini, macOS, 16 GB RAM. No real trading, exchange trading keys or private order requests. This is not a production or profitability-certified release.

## Install and test

```sh
git clone https://github.com/Golovevg/OKX-trader.git
cd OKX-trader
bash setup_macos.sh
source .venv/bin/activate
python -m unittest discover -v
```

Use the release commit identified in the accompanying release manifest, not an arbitrary later main branch. For the ZIP distribution, unpack into a new directory and start with `bash setup_macos.sh`. Never mix it with loose historical backup files. Preserve existing local data and checkpoints separately. Verify repository access and the intended revision before installing. Install Python first if necessary; no sudo or paid API is required by the setup script.

## Public market history (on the Mac)

```sh
python batch_history.py --start 2026-12-01 --end 2026-12-02 --directory data --assets BTC --markets SWAP
python okx_reference.py instruments --type SWAP --out data/swap_specs.json
python okx_reference.py funding --instrument BTC-USDT-SWAP --start 2026-12-01 --end 2026-12-02 --out data/btc_funding.json
```

The first command is a connectivity and data-coverage check, not a backtest. Inspect the batch report and validate funding coverage against independent official records. After checking available instruments and intervals, request the full history with the batch downloader; repeat identical arguments to resume. Older REST history may be unavailable, and the official archives may be required. Do not silently fill missing bars or assume current specifications apply to the past.

## Research

Copy `research_manifest.example.json` to `research_manifest.json` and configure the actual validated candles, funding, calendar and instrument assumptions for every selected asset. The example is a single-asset scenario, not the complete agreed experiment. Keep the 2026 holdout isolated from selection. See `01_TZ.md`, `15_Funding.md`, `17_Research_CLI.md`, `18_Batch.md` and `36_audit.md`.

```sh
python research_cli.py --manifest research_manifest.json --out logs/research.json
python analyst.py --result logs/research.json
```

Optional read-only research dashboard: install `streamlit` and `pandas` in the virtual environment, then `python -m streamlit run dashboard.py --server.address 127.0.0.1`. The dashboard's macOS LaunchAgent is documented in `25_mac_service.md`. The setup script does not install these optional packages.

## Local paper simulation (not OKX demo orders)

```sh
python paper_dashboard.py --config paper_config.example.json --refresh-specs-out paper_config.json
python paper_console.py --config paper_config.json --validate
python paper_dashboard.py --config paper_config.json --directory paper_state --port 8765
```

Review the refreshed instrument values before running. Open http://127.0.0.1:8765 on the Mac. The initial state is paused; the service polls public quotes, and Start enables simulated entries only. The example uses 100 USDT, BTC/ETH linear swaps and 15-minute rules, with conservative leverage; it is not the complete seven-asset, five-timeframe configuration. Keep a single process per state directory. Do not delete a checkpoint to bypass a recovery halt. Emergency exits depend on valid subsequent quotes; network delays and gaps remain possible. Do not expose this service directly to the internet.

The separate `paper_admin.py` interface requires a running PostgreSQL instance, `psycopg`, and a locally configured `PAPER_DATABASE_DSN`. Do not commit credentials. Disposable PostgreSQL integration and SIGKILL replay tests pass in CI; deployment on the target Mac and full backup/restore acceptance remain outstanding. Telegram transport and notifications are deferred by agreement beyond G1; the existing offline command router remains. the analyst uses local rules and a provider interface. Neither has a connected external service. The demo adapter builds and validates protocol messages offline; optional signed account observations are read-only and cannot transmit orders.

## G1 stabilization branch: native UI control

The stabilization branch adds opt-in local paper controls. These are not a production trading release. Bind the native UI to loopback only, disable trusted proxy headers, and do not expose or reverse-proxy the private control API to the network. The Docker UI image is not a native paper process supervisor.

From the repository root, install the UI requirements, build the UI using its package scripts, and configure both processes with the same locally generated bridge token (at least 32 characters, never committed). The native UI entrypoint is `python -m uvicorn backend:app --app-dir ui --host 127.0.0.1 --port 8080 --no-proxy-headers` with the repository root on PYTHONPATH. Operator environment:

- `OKX_PAPER_MANAGED=1` enables managed launch (default disabled).
- `OKX_PAPER_BRIDGE_TOKEN` authenticates the loopback bridge; `OKX_PAPER_BRIDGE_PORT` defaults to 8765.
- `OKX_PAPER_CONFIG` points to a locally reviewed, verified paper config.
- `OKX_PAPER_READ_DIR` points to the existing dedicated paper state directory.

Launch does not enable entries. Start enables entries only in the paper simulator. Pause cancels outstanding simulated entry orders; Emergency requests protective exits on future valid quotes. Shutdown requires paused, flat state. An accepted shutdown request is not confirmation of process exit. Recovery remains fail-closed and requires reconciliation. Applied settings are limited to supported SWAP-only configurations; changing starting capital or allocating reserve is not supported.

Optional demo account observations require `OKX_DEMO_READ_ENABLED=1` and separate read-only demo API credentials in `OKX_DEMO_API_KEY`, `OKX_DEMO_API_SECRET` and `OKX_DEMO_API_PASSPHRASE`. Use the correct official regional API host. These observations are not an atomic reconciliation, and no demo or live order transmission is enabled. Never use live credentials here.

## G1 architecture and operations

- [Current architecture](02_Architecture.md) — implemented components, modes and boundaries (G1-008).
- [Storage decision](ADR-G1-045.md) — authoritative local checkpoint and SQLite history, PostgreSQL Admin audit, transaction boundaries and failure modes.
- [Operations and recovery](G1_Operations.md) — safe startup/shutdown, coherent backups, restart and regression/profile commands.

The current state format includes `state.json.history.sqlite`: copying JSON alone is not a valid complete backup. Back up the entire stopped state directory and associated research/archival stores. Managed native UI launches the dashboard, not PostgreSQL Admin. Do not mix deployment modes or use live credentials. Local monitoring distinguishes persisted observations, the authenticated process and the worker; unavailable values are not represented as zero. Full macOS CI and target acceptance remain pending.

## Release boundaries

The original v0.2.2 baseline included 79 Python files; the stabilization branch contains subsequent fixes and regression tests. The seven intermediate duplicate/older Python copies on Drive are intentionally excluded: the current canonical modules contain their later changes. Historical audit reports remain for provenance and are not current status reports. The root duplicate CI YAML has been removed; the workflow under `.github/workflows/` remains.

Actual market data, historical contract specifications, mark-price and liquidation modelling, final holdout validation, complete funding/borrow reconciliation, target PostgreSQL deployment and backup/restore, actual macOS deployment, networked demo and sustained paper acceptance remain to be verified or completed. Test success does not establish trading profitability or guarantee a drawdown limit. Real trading remains disabled.

## Docker deployment (Intel Mac mini)

The v0.2.2 release adds a Linux/amd64 Dockerfile and Compose configuration. See
[41_Docker.md](41_Docker.md) for the exact build, test, public-data download,
research and opt-in paper dashboard commands. Docker is not required for the
native installation above. Docker image build/run must be verified on the Mac.
