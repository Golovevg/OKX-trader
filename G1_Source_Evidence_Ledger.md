# M/N source evidence ledger

Baseline ec2fcb6321ffebbf1a76d9ec86fc3aa8f06e1cbb; candidate 21ed392af20ceaa09ddee4a8305da873766cf191. Inventory from GitHub compare, 75 source/infrastructure paths. Counts of targeted mutation specifications parsed from exact candidate harness (62). Review classification is conservative reconstruction from recorded audit checkpoints, not a new independent full-line review. A zero mutation count is not evidence of no tests. Pair inspection does not prove semantic correctness. Earlier review may precede latest changes; final revision test evidence required.

| Path | Git status | Delta | Mutations | Review evidence |
|---|---|---:|---:|---|
| .dockerignore | modified | +4/-0 | 0 | Pair inspection; M checkpoints 21–26 |
| .github/workflows/mutation-audit.yml | added | +37/-0 | 0 | New file inspected or developed; baseline absent |
| .github/workflows/postgres-crash.yml | added | +35/-0 | 0 | New file inspected or developed; baseline absent |
| .github/workflows/research-ci.yml | modified | +30/-0 | 0 | Pair inspection; M checkpoints 21–26 |
| .github/workflows/router-profile.yml | added | +39/-0 | 0 | New file inspected or developed; baseline absent |
| .github/workflows/runtime-memory.yml | added | +30/-0 | 0 | New file inspected or developed; baseline absent |
| .github/workflows/runtime-profile.yml | added | +41/-0 | 0 | New file inspected or developed; baseline absent |
| account_snapshot.py | modified | +13/-6 | 0 | Pair inspection; M checkpoints 1–8 |
| audit_independent.py | added | +290/-0 | 0 | New file inspected or developed; baseline absent |
| audit_mutation.py | added | +195/-0 | 0 | New file inspected or developed; baseline absent |
| backtest.py | modified | +40/-14 | 1 | Pair inspection; M checkpoints 1–8 |
| benchmark_memory.py | added | +59/-0 | 0 | New file inspected or developed; baseline absent |
| benchmark_reproducibility.py | added | +62/-0 | 0 | New file inspected or developed; baseline absent |
| benchmark_router_atomic.py | added | +80/-0 | 0 | New file inspected or developed; baseline absent |
| benchmark_runtime.py | added | +124/-0 | 0 | New file inspected or developed; baseline absent |
| decision_journal.py | added | +52/-0 | 0 | New file inspected or developed; baseline absent |
| demo_adapter.py | modified | +44/-1 | 0 | Pair inspection; M checkpoints 1–8 |
| deployment_diagnostics.py | modified | +4/-1 | 0 | Pair inspection; M checkpoints 9–15 |
| docker_paper.py | modified | +1/-19 | 0 | Pair inspection; M checkpoints 9–15 |
| durable_capital.py | modified | +12/-8 | 2 | Pair inspection; M checkpoints 1–8 |
| equity_history.py | added | +82/-0 | 0 | New file inspected or developed; baseline absent |
| evaluation_protocol.py | modified | +29/-3 | 3 | Pair inspection; M checkpoints 1–8 |
| execution_sim.py | modified | +51/-9 | 6 | Candidate and partial pair/delta inspection; full pair not certified |
| financial_model.py | modified | +1/-1 | 4 | Pair inspection recorded; K |
| funding_alignment.py | modified | +3/-3 | 0 | Pair inspection recorded; K |
| funding_reconcile.py | modified | +1/-1 | 3 | Pair inspection recorded; K |
| multi_runtime.py | modified | +203/-28 | 3 | Pair inspection; M checkpoints 1–8 |
| okx_clock.py | modified | +2/-1 | 0 | Pair inspection recorded; K |
| okx_data.py | modified | +20/-4 | 0 | Pair inspection; M checkpoints 1–8 |
| okx_instrument_read.py | modified | +2/-1 | 0 | Pair inspection recorded; K |
| okx_protection.py | modified | +7/-2 | 4 | Pair inspection; M checkpoints 1–8 |
| okx_reference.py | modified | +4/-7 | 0 | Pair inspection; M checkpoints 1–8 |
| okx_resume.py | modified | +5/-3 | 0 | Pair inspection; M checkpoints 1–8 |
| okx_ws_protocol.py | modified | +2/-1 | 0 | Pair inspection recorded; K |
| order_lifecycle.py | modified | +6/-1 | 5 | Candidate and partial pair/delta inspection; full pair not certified |
| paper_admin.py | modified | +74/-24 | 0 | Pair inspection; M checkpoints 9–15 |
| paper_analytics.py | modified | +43/-11 | 0 | Pair inspection; M checkpoints 9–15 |
| paper_config_manager.py | modified | +35/-19 | 0 | Pair inspection; M checkpoints 9–15 |
| paper_console.py | modified | +203/-16 | 0 | Pair inspection; M checkpoints 9–15 |
| paper_cycle.py | modified | +142/-31 | 0 | Pair inspection; M checkpoints 9–15 |
| paper_dashboard.py | modified | +38/-10 | 0 | Pair inspection; M checkpoints 9–15 |
| paper_settings.py | modified | +14/-12 | 0 | Pair inspection; M checkpoints 9–15 |
| portfolio_optimizer.py | modified | +5/-2 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| portfolio_v3.py | modified | +59/-28 | 1 | Candidate and partial pair/delta inspection; full pair not certified |
| portfolio_walkforward.py | modified | +7/-2 | 0 | Pair inspection; M checkpoints 1–8 |
| portfolio_walkforward_v2.py | modified | +8/-3 | 1 | Pair inspection; M checkpoints 1–8 |
| portfolio_walkforward_v3.py | modified | +13/-4 | 0 | Pair inspection; M checkpoints 1–8 |
| position_ledger.py | modified | +6/-1 | 5 | Pair inspection; M checkpoints 1–8 |
| recovery.py | modified | +47/-20 | 3 | Pair inspection; M checkpoints 1–8 |
| research_cli.py | modified | +1/-1 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| risk_engine.py | modified | +7/-6 | 14 | Pair inspection; M checkpoints 1–8 |
| runtime_cache.py | added | +140/-0 | 0 | New file inspected or developed; baseline absent |
| runtime_history.py | added | +120/-0 | 1 | New file inspected or developed; baseline absent |
| runtime_telemetry.py | added | +77/-0 | 0 | New file inspected or developed; baseline absent |
| strategies.py | modified | +39/-15 | 0 | Pair inspection; M checkpoints 1–8 |
| strategy_router.py | modified | +174/-14 | 3 | Pair inspection; M checkpoints 1–8 |
| telegram_monitor.py | modified | +17/-0 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/Dockerfile | modified | +1/-1 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/backend.py | modified | +140/-7 | 1 | Pair inspection; M checkpoints 9–15 |
| ui/browser_e2e.py | modified | +53/-0 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/evaluation_jobs.py | modified | +5/-6 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/experiments.py | modified | +3/-0 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/monitor.py | modified | +67/-3 | 0 | Pair inspection; M checkpoints 9–15 |
| ui/operational_reports.py | modified | +11/-5 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/portfolio_analysis.py | modified | +8/-3 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/research_jobs.py | modified | +73/-12 | 2 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/result_analysis.py | modified | +34/-4 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/src/ExperimentLab.tsx | modified | +23/-8 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/src/PortfolioOptimization.tsx | modified | +5/-5 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/src/SystemMonitor.tsx | modified | +12/-6 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/src/TradingSettings.tsx | modified | +8/-2 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/src/TradingTerminal.tsx | modified | +64/-10 | 0 | Pair inspection; M checkpoints 21–26 |
| ui/terminal.py | modified | +73/-17 | 0 | Candidate and partial pair/delta inspection; full pair not certified |
| ui/trading_config.py | modified | +6/-3 | 0 | Pair inspection; M checkpoints 9–15 |
| walkforward.py | modified | +1/-1 | 0 | Pair inspection; M checkpoints 1–8 |

## Remaining source-review gaps

- execution_sim.py
- order_lifecycle.py
- portfolio_optimizer.py
- portfolio_v3.py
- research_cli.py
- telegram_monitor.py
- ui/browser_e2e.py
- ui/evaluation_jobs.py
- ui/experiments.py
- ui/portfolio_analysis.py
- ui/research_jobs.py
- ui/terminal.py

## Test inventory

| Path | Status | Delta |
|---|---|---:|
| test_account_snapshot.py | modified | +18/-0 |
| test_audit_mutation_gate.py | added | +33/-0 |
| test_backtest.py | modified | +57/-0 |
| test_benchmark_reproducibility.py | added | +22/-0 |
| test_benchmark_runtime.py | added | +10/-0 |
| test_demo_adapter.py | modified | +30/-0 |
| test_deployment_diagnostics.py | modified | +16/-0 |
| test_docker_paper.py | modified | +29/-0 |
| test_durable_capital.py | modified | +23/-0 |
| test_equity_history_validation.py | added | +45/-0 |
| test_evaluation_protocol.py | modified | +29/-0 |
| test_execution_sim.py | modified | +70/-0 |
| test_financial_model.py | modified | +11/-0 |
| test_funding_alignment.py | modified | +3/-0 |
| test_funding_reconcile.py | modified | +49/-0 |
| test_g1_protection_capital.py | modified | +10/-0 |
| test_g1_research_quality.py | modified | +13/-3 |
| test_incremental_parity.py | added | +71/-0 |
| test_multi_runtime.py | modified | +273/-0 |
| test_okx_data.py | modified | +16/-0 |
| test_okx_read_core.py | modified | +11/-0 |
| test_okx_reference.py | modified | +3/-0 |
| test_okx_resume.py | modified | +21/-0 |
| test_okx_ws_protection.py | modified | +50/-0 |
| test_order_lifecycle.py | modified | +42/-1 |
| test_p0_poll.py | modified | +2/-2 |
| test_paper_admin.py | modified | +145/-0 |
| test_paper_config_manager.py | modified | +66/-0 |
| test_paper_console.py | modified | +232/-0 |
| test_paper_crash.py | added | +119/-0 |
| test_paper_cycle.py | modified | +91/-1 |
| test_paper_dashboard.py | modified | +53/-0 |
| test_portfolio.py | modified | +45/-0 |
| test_portfolio_optimizer.py | modified | +97/-0 |
| test_portfolio_walkforward.py | modified | +11/-0 |
| test_portfolio_walkforward_v2.py | modified | +6/-0 |
| test_position_ledger.py | modified | +42/-0 |
| test_postgres_crash.py | added | +219/-0 |
| test_recovery.py | modified | +10/-0 |
| test_risk_engine.py | modified | +54/-0 |
| test_runtime_telemetry.py | added | +41/-0 |
| test_stage39_1.py | modified | +13/-0 |
| test_strategy_router.py | modified | +231/-5 |
| test_telegram_monitor.py | modified | +20/-0 |
| test_walkforward.py | modified | +16/-0 |
| ui/test_backend.py | modified | +205/-2 |
| ui/test_evaluation_jobs.py | modified | +24/-2 |
| ui/test_monitor.py | modified | +56/-0 |
| ui/test_research_e2e.py | modified | +2/-0 |
| ui/test_research_jobs.py | modified | +95/-0 |
| ui/test_result_analysis.py | modified | +73/-0 |
| ui/test_terminal.py | modified | +91/-0 |
| ui/test_trading_config.py | modified | +20/-0 |

45 legacy test files were previously reconciled at line/fixture level, not formal semantic equivalence. Eight new test files. Strict mutation job 149985900032 exact candidate: 62/62 killed; PostgreSQL job 149985899505: 5/5. M24 repeated profile job 149985899320: 30 fresh processes, matching outcome digests, median overhead 4.0/4.7/12.3% at 1/10/40 instruments; P95 0.417/3.863/19.508 ms. No agreed production latency budget or target Mac qualification. Full regression pending. M/N open.

## Changed-block reconciliation — 2026-12-11 16:11 MSK

All twelve remaining paths have now received explicit baseline/candidate changed-block comparison at 21ed392: portfolio_optimizer, research_cli, telegram_monitor, ui/experiments, ui/evaluation_jobs, ui/portfolio_analysis (contiguous prefix/suffix comparison); execution_sim, order_lifecycle, portfolio_v3, ui/browser_e2e, ui/research_jobs, ui/terminal (line-sequence LCS comparison). The latter six exact baseline/candidate line counts: 68/110, 69/74, 246/277, 58/111, 265/326, 72/128 respectively. No missing inventory paths. This closes the inventory/delta reconciliation task, not exhaustive semantic verification. Execution depth, order time, residual portfolio exits, browser mocks, queue integrity and UI snapshot validation are covered by prior targeted regressions. Residual concerns: aggregate VWAP rounding; liquidity proxy and residual risk qualification; holdout provenance against concurrent file edits; terminal preview is not full ancestry replay; Telegram integration deferred. Do not equate observed checksum consistency with authenticity. All remain explicit scope limitations for subsequent phases.

M24 optimized exact 21ed392: run 48785853476 job 149985899320 artifact 16522696893, 30 processes, identical workload digests. Median wall ms baseline/candidate 0.3727495/0.3877965, 3.5629095/3.731432, 14.4310395/16.2089895. Relative overhead 4.0/4.7/12.3%; P95 0.399577/0.417053, 3.734888/3.862897, 15.2352/19.508105. Separate runner from original profile, compare relative ratios only. Strict mutation 48785853518 job 149985900032 62/62, gate failures empty, four gate tests passed. PostgreSQL 48785853483 job 149985899505 five tests passed. No agreed production performance threshold; target Mac and full regression still require evidence. No merge.
