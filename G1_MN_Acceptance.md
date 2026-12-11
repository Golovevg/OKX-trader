# Batch M/N — scoped acceptance and residual risk register
Date: 2026-12-11 16:21 MSK.
Decision: conditional acceptance of changed-source reconciliation (M) and targeted test audit (N); no unconditional release acceptance.
Baseline: ec2fcb6321ffebbf1a76d9ec86fc3aa8f06e1cbb.
Evidence revision: ffdcb8d2ac1fff24d226c50a4cf465304a029a51.
Production/test code unchanged from 21ed392af20ceaa09ddee4a8305da873766cf191.
Frozen diagnostic bypass: 3e8a8823931e0d144c5a4d0785999335a4e21ac9; not a merge candidate.

## Evidence
- G1_Source_Evidence_Ledger.md: 75 source/infrastructure paths reconciled, including changed-block comparisons and new-file review; 45 existing tests reconciled at line/fixture level; eight new test files. This is not exhaustive semantic verification.
- 84 cumulative addressed findings and coverage improvements, not 84 production defects.
- Exact revision mutation run 48789712495, job 149999224498: 62/62 killed, no survivors/errors, four gate unit tests passed. Main 29/39 applicable, 10 survivors, 23 unavailable anchors.
- Exact revision offline run 48789712382: Linux 3.11 and 3.12, engine image, UI, both UI architectures, Chromium and independent-financial-audit all successful. macOS 3.11 job 149999224889 and 3.12 job 149999224871 queued at observation. No pass claimed for queued jobs.
- Exact revision PostgreSQL run 48789712389 success.
- Exact revision M24 performance run 48789712364 success. Optimized profile on identical code 21ed392 run 48785853476: matching outcome digests across 30 processes; median overhead 4.0/4.7/12.3% at 1/10/40 instruments, P95 0.417/3.863/19.508 ms; not end-to-end or target Mac qualification.
- Independent financial evidence 202/202 G1 vs 198/202 main, no unexpected discrepancies. Synthetic cases do not prove profitability.

## Open residual risks and evidence required
| ID | Risk | Priority | Closure phase | Required evidence |
|---|---|---|---|---|
| R-MN-01 | Historical fixed-strategy effectiveness unqualified | High | Q | Independent frozen candidate, chronological holdout, predeclared criteria, actual historical input provenance |
| R-MN-02 | Liquidity and execution proxies | High | Q | Market-specific depth/volume, fees, slippage, partial fills, adverse residual exposure and stress tests |
| R-MN-03 | Dependency security and reproducibility | High | O | Direct/transitive dependency inventory, vulnerability review, resolved version locks, clean build |
| R-MN-04 | macOS CI queued | High | P | Successful Python 3.11 and 3.12 jobs on same code; any failures remediated and retested |
| R-MN-05 | Target Mac unqualified | High | P | Actual target architecture/OS runtime, sustained load, restart, resource and latency evidence |
| R-MN-06 | Nonexhaustive mutation/semantic coverage | High | Second audit | Independent inspection including unchanged main modules, boundaries, failure cases and explicit coverage gaps |
| R-MN-07 | Aggregate VWAP Decimal rounding | Medium | Second audit | Independent notional/fee/ledger conservation under repeated partial fills; bounded error or exact accounting remediation |
| R-MN-08 | Concurrent input edits and research provenance | High | Q / second audit | Immutable or verified input snapshot, binding of consumed bytes to manifests, holdout isolation under concurrent changes |
| R-MN-09 | Residual M24 overhead and no agreed latency budget | Medium | P | Establish workload and resource/latency budgets and validate on target hardware |
| R-MN-10 | UI history preview not full ancestry replay | Medium | P / second audit | Corrupt-head/ancestor/preview tests, engine recovery authority and clear degraded-state UI behavior |
| R-MN-11 | Required CI branch protection not confirmed | High | R | Verify repository merge gate settings and require applicable checks for final revision |
| R-MN-12 | Telegram integration deferred | Deferred | Separate phase | Explicit authorization, read-only security and operational qualification; no integration expansion now |

## Acceptance boundaries
M inventory and changed-block reconciliation completed within documented scope. N curated mutation gate passed, not exhaustive mutation coverage. Conditional M/N acceptance records these results and transfers unresolved verification obligations to the named phases; it does not waive them. Full integration and release gates remain open, particularly macOS. No risk is declared closed without its required evidence. No approval of a numerical performance limit is inferred. No production merge, live or demo execution. Main remains unchanged, bypass frozen. Continue to O after scoped documentation; if user requires unconditional M/N closure before O, macOS remains blocking. Final release requires R and second independent audit. 
