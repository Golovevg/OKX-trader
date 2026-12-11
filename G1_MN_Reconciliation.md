# Batch M/N reconciliation — 2026-12-11

Baseline: ec2fcb6321ffebbf1a76d9ec86fc3aa8f06e1cbb
Reviewed candidate: 6a9ffd1276519c0b629126834ebf51d97fdd6178
Corrected bypass: 6455db1c8fbfe5b0329325c555f61342753b54e5

Inventory: 130 paths, 73 source/infrastructure paths, 45 modified legacy tests, seven new test files and five documents. This inventory is not a certification of complete semantic review. Earlier review checkpoints are recorded in PR #1 and G1_Independent_Audit.md.

## Source inventory and targeted mutation scope

| Path | Git status | Targeted mutation specifications |
|---|---|---:|
| .dockerignore | modified | 0 |
| .github/workflows/mutation-audit.yml | added | 0 |
| .github/workflows/postgres-crash.yml | added | 0 |
| .github/workflows/research-ci.yml | modified | 0 |
| .github/workflows/runtime-memory.yml | added | 0 |
| .github/workflows/runtime-profile.yml | added | 0 |
| account_snapshot.py | modified | 0 |
| audit_independent.py | added | 0 |
| audit_mutation.py | added | 0 |
| backtest.py | modified | 0 |
| benchmark_memory.py | added | 0 |
| benchmark_reproducibility.py | added | 0 |
| benchmark_runtime.py | added | 0 |
| decision_journal.py | added | 0 |
| demo_adapter.py | modified | 0 |
| deployment_diagnostics.py | modified | 0 |
| docker_paper.py | modified | 0 |
| durable_capital.py | modified | 2 |
| equity_history.py | added | 0 |
| evaluation_protocol.py | modified | 3 |
| execution_sim.py | modified | 6 |
| financial_model.py | modified | 4 |
| funding_alignment.py | modified | 0 |
| funding_reconcile.py | modified | 3 |
| multi_runtime.py | modified | 0 |
| okx_clock.py | modified | 0 |
| okx_data.py | modified | 0 |
| okx_instrument_read.py | modified | 0 |
| okx_protection.py | modified | 4 |
| okx_reference.py | modified | 0 |
| okx_resume.py | modified | 0 |
| okx_ws_protocol.py | modified | 0 |
| order_lifecycle.py | modified | 5 |
| paper_admin.py | modified | 0 |
| paper_analytics.py | modified | 0 |
| paper_config_manager.py | modified | 0 |
| paper_console.py | modified | 0 |
| paper_cycle.py | modified | 0 |
| paper_dashboard.py | modified | 0 |
| paper_settings.py | modified | 0 |
| portfolio_optimizer.py | modified | 0 |
| portfolio_v3.py | modified | 0 |
| portfolio_walkforward.py | modified | 0 |
| portfolio_walkforward_v2.py | modified | 1 |
| portfolio_walkforward_v3.py | modified | 0 |
| position_ledger.py | modified | 5 |
| recovery.py | modified | 3 |
| research_cli.py | modified | 0 |
| risk_engine.py | modified | 14 |
| runtime_cache.py | added | 0 |
| runtime_history.py | added | 0 |
| runtime_telemetry.py | added | 0 |
| strategies.py | modified | 0 |
| strategy_router.py | modified | 0 |
| telegram_monitor.py | modified | 0 |
| ui/Dockerfile | modified | 0 |
| ui/backend.py | modified | 0 |
| ui/browser_e2e.py | modified | 0 |
| ui/evaluation_jobs.py | modified | 0 |
| ui/experiments.py | modified | 0 |
| ui/monitor.py | modified | 0 |
| ui/operational_reports.py | modified | 0 |
| ui/portfolio_analysis.py | modified | 0 |
| ui/research_jobs.py | modified | 0 |
| ui/result_analysis.py | modified | 0 |
| ui/src/ExperimentLab.tsx | modified | 0 |
| ui/src/PortfolioOptimization.tsx | modified | 0 |
| ui/src/SystemMonitor.tsx | modified | 0 |
| ui/src/TradingSettings.tsx | modified | 0 |
| ui/src/TradingTerminal.tsx | modified | 0 |
| ui/terminal.py | modified | 0 |
| ui/trading_config.py | modified | 0 |
| walkforward.py | modified | 0 |

## Confirmed execution evidence

Three-way mutation run 48772191753 job 149938892332: main 29/39, corrected bypass 46/46, G1 50/50; no infrastructure errors. Historical test-only bypass preserved at 9f23e0780beb12185129b5f900c8dd2485985598. Independent run 48770237053 confirms 202/202 on both corrected branches, 198/202 on original main; exactly four changed observations. N14 correction confirmed by mutation run above. 73 addressed findings/coverage corrections, not 73 production defects.

## Remaining acceptance limitations

Targeted mutations do not cover every changed module. In particular runtime persistence, strategy routing, research job integrity, backtest and portfolio liquidity, and UI command validation need explicit coverage assessment. Source inventory does not establish full review of every path; retain open status for M/N until evidence reconciled. Physical target Mac, historical strategy qualification and dependency audit remain separate. No merge or live/demo orders.

## Checkpoint 2026-12-11 14:40 MSK — expanded targeted mutation acceptance

Exact tested G1 db26d4a62a75414af84ae9976b255c1b083a0da5; bypass 3a02fe05a1dd1adb1b2aeecb5801a0ccc208d95f. Run 48774470369 job 149946661561 artifact 16517344851: main 29 killed, 10 survived, 21 unavailable anchors; bypass 46 killed, 14 unavailable anchors; G1 60 killed, zero survived, zero errors. AUD-N15–N20 confirmed. Expanded scope adds ten specifications across seven modules: multi_runtime (2), runtime_history (1), strategy_router (2), backtest (1), portfolio_v3 (1), ui/research_jobs (2), ui/backend (1). Total 18 targeted modules. 79 cumulative addressed findings/coverage corrections, not 79 production defects.

Independent comparison run 48774470506 job 149946662310 artifact 16518930065: main 198/202, bypass and G1 202/202, no unexpected differences. Bypass non-Mac regression jobs and PostgreSQL passed. macOS pending. Targeted mutation acceptance for the enumerated 60 specifications is satisfied. This is not exhaustive mutation of all source lines. M source-pair evidence reconciliation remains open; N broader coverage assessment and final gate remain open. No merge or private exchange execution.

## Accepted branch policy — 2026-12-11 15:12 MSK

User-approved decision: original main remains immutable for the audit; PR #1 G1 is the sole production remediation and intended merge candidate. PR #2 bypass is a diagnostic control only, not a second production branch and not intended for merge. Freeze its observed head 3e8a8823931e0d144c5a4d0785999335a4e21ac9. Preserve test-only checkpoint 9f23e0780beb12185129b5f900c8dd2485985598. Do not duplicate G1 production changes in bypass. Historical missing mutation anchors are comparison limitations, not evidence that the underlying requirements are unnecessary. Assess each requirement against G1 and remediate any remaining G1 defects.

Exact G1 8ed179b540868939e43f809651be53c3ab04beaa: standalone strict mutation run 48776984852 job 149955281933, all 60 killed, four gate unit tests passed, gate_failures []. Three-way run 48779960063 job 149965495937: original main 29/39, bypass 49/49, G1 60/60, gate_failures []. Bypass three additional corrections confirmed by shared mutation evidence. Independent run 48779960085 job 149965495869: main 198/202, bypass and G1 202/202, no unexpected differences. 82 cumulative addressed findings and coverage improvements, not 82 production defects.

The eleven remaining bypass unavailable anchors are holdout_boundary, fixed_min_trades, fixed_residual_position, runtime_shutdown_type, runtime_history_count, router_revised_candle, router_history_gap, backtest_volume_bound, portfolio_volume_bound, research_result_seal, ui_control_origin. Each corresponding G1 mutation was killed in the exact standalone strict run; no exemption in G1. This establishes targeted requirement evidence, not comprehensive qualification of those components. No need to port G1-specific features into a diagnostic branch. M per-path evidence reconciliation and N final scoped acceptance still open. No merge, live or demo execution authorized by this decision.

## M24/M25 verified and M24 performance evidence — 2026-12-11 15:29 MSK

G1 b55434c000df29f8a15a0d43a0a1b3a99b7969dc: strict mutation run 48781203503 job 149969801362, 62/62 killed, no survivors/errors, four gate tests passed. New router_atomic_poll and runtime_cash_read_halt mutations killed. PostgreSQL run 48781203583 passed. Independent run 48781203655 job 149969802683: G1 202/202, main 198/202, no unexpected differences. 84 cumulative addressed findings and coverage improvements, not 84 production defects.

M24 scanner profile run 48782296488 job 149973575700 artifact 16522330246 compares exact pre-fix G1 c1a477cfd9a8ed82b3cea6d7bf9c61a2819a97c8 with 997944add3d83740a9505a70a28dde32410db3ff. Linux x86_64, Python 3.12.16, four logical CPUs. Five fresh processes per revision per workload, 100 measured polls each, 200 bars, 4 strategies per instrument, 1/10/40 instruments. 3000 measured polls. Identical state/decision/history digests within each workload. No disk checkpoint, network or exchange effects measured.

| Instruments | Median wall ms before/after | Median CPU ms before/after | Median per-run P95 ms before/after | Median peak RSS bytes before/after |
|---:|---:|---:|---:|---:|
| 1 | 0.234318 / 0.306297 | 0.2333325 / 0.3053355 | 0.264979 / 0.331961 | 27422720 / 27508736 |
| 10 | 2.271174 / 3.027469 | 2.2698585 / 3.0260265 | 2.400648 / 3.359944 | 29655040 / 29958144 |
| 40 | 9.2514315 / 13.7364935 | 9.243044 / 13.7318915 | 10.191354 / 18.69283 | 35979264 / 36855808 |

Absolute overhead is small for this synthetic workload; relative CPU/wall overhead is measurable (31–49%). No target hardware or end-to-end latency threshold was agreed, so performance acceptance is not asserted. Consider specialized independent state cloning instead of generic deepcopy, retaining atomicity; requires rerun of M24 mutation and parity benchmark. Latest exact candidate 997944ad financial audit job 149973574836 passed 202/202; PostgreSQL run 48782296231 passed. Full regression CI and source evidence reconciliation remain open.
