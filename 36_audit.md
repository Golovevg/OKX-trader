# Stage 36 audit — 2026-12-09
Basis: local working tree and original 01_TZ.md, 04_Roadmap.md, 02_Architecture.md, 03_Research.md inside OKX-trader-offline-v0.1.zip. Not a verified Git checkout.
183 existing tests passed; compileall and bash syntax check passed. No live API, real history, PostgreSQL or Intel Mac acceptance.

| Requirement | Status |
|---|---|
| R00 specification | documented |
| R01 infrastructure | partial; setup lacks psycopg, CI runs not verified |
| R02 data | collectors/validators, no actual historical dataset |
| R03 strategies | four implemented, paper exit parity missing |
| R04 backtest | conditional scenario model |
| R05 risk | partial, recovery and exit safety gaps |
| R06 optimizer | rolling OOS implemented; final holdout and full acceptance absent |
| R07 web | local paper UI and JSON settings, DB unverified |
| R08 Telegram | offline read-only router only |
| R09 AI | provider interface and deterministic rules only |
| R10 demo | offline protocol builder, no exchange acceptance |
| R11 live | blocked as required |

## Findings
P0: recovery.decode halts simulator; multi_runtime.tick returns immediately when halted, so recovered positions cannot be managed. Corrupt primary also prevents subsequent persist even after backup recovery.
P0: paper_cycle collects all candles and quotes before any tick; one instrument failure blocks other instruments' exits. Console lock spans network polling.
P0: paper router enters on nonzero targets, but runtime exits on fixed brackets rather than strategy target changes. Research/paper parity absent. Paper funding, borrow, mark price and liquidation absent.
P1: paper_admin.collect rearchives every fill with mutable order status, so content hash dedup cannot guarantee one event per fill. Decision index resets on restart. Crash window before collect loses signals. Full history rewritten each poll; unbounded memory and IO.
P1: config load does not validate all strategy parameters before applying. Config manager does not establish a durable applied event transaction.
P1: initial paper example 10000 vs original 100 USDT; 2 assets vs 7; 15m only vs 5 TF; swap only vs swap and margin. 3x cap vs original maximum 10x is conservative, not itself a defect.
P1: research example BTC 2024–25 only; original 2021–23 train, 2024–25 validation, 2026 holdout. 140 base combinations, up to 560 with market/side. Final holdout runner and aggregate >=200 trades acceptance missing. No profitability claim.
P1: setup_macos.sh does not install psycopg; no integrated launchd admin service; no real PostgreSQL or Intel macOS test. Telegram has no transport; AI has no actual external provider implementation.

## Next gates
1. Fix recovery, independent quote/exit processing, strategy parity, financial model and event identities; regression tests.
2. Restore 100 USDT research configuration and full experiment matrix; download/validate actual history on Mac; explicit historical cost limitations.
3. Run walk-forward and frozen holdout once; PF >=1.5, Sharpe >=1, DD <=15%, >=200 trades, positive expectancy/OOS, stability. No optimization on holdout.
4. Install and test PostgreSQL, integrated local service, failure recovery, monitoring, Intel Mac 24/7 soak.
5. Demo exchange integration only after separate authorization; live remains blocked.
