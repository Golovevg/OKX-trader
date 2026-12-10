# Offline trading safety audit — 2026-12-10
Scope: source review of risk gate, scanner, execution simulator, recovery, multi runtime, public polling and demo request adapter. No private exchange connection; no real order tests.

| Finding | Severity | State |
|---|---|---|
| Demo adapter has no authenticated transport or actual fill reconciliation | Critical for live | Blocked |
| Simulated stops/targets depend on valid quote ticks and available liquidity; no exchange-native protection | Critical for live | Blocked |
| Gap, partial fills and delayed exit can exceed 15% drawdown | High | Model limitation |
| Restart cancels open orders and latches entry halt; protective exit requires new valid ticks | High | Existing behavior; verify on server |
| Mode change previously halted simulator and could strand simulated positions permanently | High | Preserve risk latch and cancel entries; return to research mode permits protective exits |
| Signal reversal with unfilled entry retained reservation until next tick | Medium | Release reservation after confirmed local cancellation |
| Shutdown could release single-writer lock after timed join while worker still running | High | Join worker before releasing lock |
| Borrow and funding settlement in paper runtime not fully integrated with actual exchange accrual | High | Blocked |
| No demonstrated live reduce-only lifecycle, protective order acknowledgement, exchange-position reconciliation, liquidation model, or credential security | Critical for live | Blocked |
| Portfolio allocation diagnostics are not joint position-level risk verification | High | Blocked |

No automatic resume or live authorization. Test synthetic behavior first; then isolated paper, then demo with explicit operator approval. Do not treat risk limit as guaranteed realized loss bound. No changes to exchange transport or credentials.
