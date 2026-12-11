# Independent acceptance harness — initial scope

Baseline main: ec2fcb6321ffebbf1a76d9ec86fc3aa8f06e1cbb. Candidate: exact CI checkout (reported SHA).
The parent reference uses rational numbers, signed cash flows, an exhaustive feasible lot grid, and a fixed execution schedule. No production imports in reference computation. A deterministic seed generates 64 finance, 64 ledger and 64 risk scenarios; one execution sequence and three strict-input cases are included. Engines are loaded in separate isolated subprocesses from explicit checkouts. Baseline known failures are named individually; any new mismatch or candidate failure fails CI. Numerical comparisons use relative/absolute tolerance 1e-22, never binary floats. The report records both exact SHAs and mismatches.

This is scoped independent verification, not real historical qualification, a model of OKX liquidation, full portfolio/backtest parity, or a full audit. Expand with multi-instrument reservations, deeper order-book execution, funding/borrow settlement, crash/restart and mutation checks before final acceptance. The reference is test code only; no connection to trading paths. Main is not modified. No API credentials, private exchange calls or orders.

The independent CI job explicitly checks out PR head (not the generated merge commit) and asserts its expected SHA. First run 48721434143 checked merge commit d27af47599d45c862bdcf1e80a9b48b85d3b31c5; Git tree 14196251d8e4b2c166630d8a912b3883406f9262 was verified identical to branch commit 388d17c78bfce316a83acdaa7dc8b361dcc4e335. It reported main 193/196 and candidate 196/196; three named baseline input-validation defects.

## Batch L — expanded independent scope

Exact candidate 8af6eea6fa2c47105727bd3124a0ed5d02776605: run 48724030706, job 149777076119, artifact 16492096763. Main 196/200, G1 200/200, zero unexpected mismatches. Added aggregate/group reservations, isolated long/short margin settlement, book depth and shared liquidity, corrupt snapshot fallback. All ten research CI jobs successful.

Exact candidate 59d4d4e0f9602b91f1b17e7760447e87fd406f77: run 48724394510, job 149778266207, artifact 16490963232. Main 198/202, G1 202/202, zero unexpected mismatches, Python 3.12.16. Added simultaneous two-instrument long/short portfolio cash-flow reference and SIGKILL at checkpoint publication boundary. Baseline has three known strict-input defects and one unsupported book-depth capability, not four regressions. Checkout cleanliness and Python version are checked/reported. The SIGKILL probe covers checkpoint publication, not every production runtime crash boundary; portfolio probe is synthetic and narrow. No historical qualification, physical Mac qualification or general regression-free claim follows from these results. Main unchanged.


### Batch M performance evidence (2026-12-11)

Exact scaling revision: cc2a956d3743f989ac193c4303a60aaf98a143f9.
Workflow run 48749888124, job 149862744872: successful. Linux x86_64,
Python 3.12.16, four logical CPUs. Five fresh processes per mode and workload,
alternating mode order, 40 runs total. Financial results equal within each
workload. Median values below (full rewrite / segmented).

| Trades | Wall s | CPU s | RSS bytes | Write bytes | Checkpoint P95 ms |
|---:|---|---|---|---|---|
|100|0.708 / 1.5374|0.5092 / 1.2285|24838144 / 25227264|31051776 / 19668992|2.006 / 4.501|
|200|2.3133 / 3.4193|1.7724 / 2.7284|25702400 / 25309184|119123968 / 43233280|3.719 / 4.494|
|400|7.8586 / 7.1621|6.5466 / 5.7889|27402240 / 26087424|467861504 / 90845184|6.23 / 4.563|
|800|28.1893 / 14.7003|25.038 / 11.8902|31289344 / 26624000|1857093632 / 185724928|11.169 / 4.591|

P95 ranges for segmented: 4.303–4.522, 4.412–4.622, 4.417–4.591,
4.561–4.593 ms respectively. Writes deterministic within each mode/workload.
CPU and elapsed-time advantage observed at 400 and 800, not 100 or 200.
No universal crossover or asymptotic proof, no comparison of complete main
versus G1, no target Mac qualification. FullRewrite uses current G1 engine
with prior persistence algorithm. Persistent-size measurement includes
recovery side effects; no isolated pre/post recovery size claim.
Raw evidence: https://github.com/Golovevg/OKX-trader/actions/runs/48749888124/job/149862744872

Batch M targeted AUD-M21, M22, M23 checks passed (browser jobs 149863098895,
149868263358; Linux P95 regression 149856140027). 55 addressed findings
confirmed by targeted tests, not complete branch acceptance.
Source-pair coverage reconciliation remains open.
