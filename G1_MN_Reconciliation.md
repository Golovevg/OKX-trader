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
