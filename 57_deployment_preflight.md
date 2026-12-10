# P1.10 isolated deployment diagnostics

Run from the repository root on the Mac mini:

```sh
git pull --ff-only
python3 deployment_diagnostics.py --workspace workspace
docker compose -f compose.diagnostics.yaml config
docker compose -f compose.diagnostics.yaml build
docker compose -f compose.diagnostics.yaml run --rm preflight
```

The diagnostic service has no network, no published port, read-only workspace access and no credentials. It does not stop or modify existing containers, initialize databases, run trading, fetch historical data, or deploy the trading engine. Use --strict with the Python CLI to obtain exit code 2 for missing prerequisites. The optional websockets dependency is not included in the existing offline image; a missing dependency is expected there. Read-only SQLite WAL access can fail without sidecar access; report unreadable instead of writing or assuming empty. The writable flag reflects the diagnostic process's permissions, not engine readiness.

Existing UI deployment remains separate: inspect ui/compose.yaml before using its profiles. Do not remove volumes, prune Docker, or stop unrelated Garmin/PostgreSQL/Dashboard services. Keep credentials outside Git. No live or Demo execution approval.

Four synthetic diagnostics tests. Actual Mac mini deployment, exchange authentication, historical data quality, full account reconciliation, live risk gates and UI/engine integration are still acceptance blockers.