# 43 — OKX V5 demo integration requirements
Reviewed 2026-12-10. Design only; no private requests, credentials or orders executed.
## Official references
- https://www.okx.com/docs-v5/en/ — REST Authentication, Demo Trading Services, Trade, Account, Public Data.
- https://www.okx.com/docs-v5/trick_en/ — order lifecycle and recovery guidance.
- https://www.okx.com/docs-v5/log_en/ — API changelog, including 2026 order-channel changes.
- https://app.okx.com/docs-v5/en/ — detailed order, algo and instrument schemas.
Regional account/API domains must be verified before implementation. Do not select a domain based on IP geolocation or automatically fall back to production.
## Requirements and acceptance matrix
| ID | Interface / requirement | Implementation acceptance |
|---|---|---|
| D01 | Demo REST uses explicit simulated-trading header and demo-specific credentials; private WS demo host | No live mode, no host fallback, no credential logging, no withdrawal permission |
| D02 | REST signature HMAC-SHA256 then Base64 over exact timestamp, uppercase method, path including query, serialized body | Golden vector tests; bytes signed equal bytes sent; UTC milliseconds; clock check against GET /api/v5/public/time; local drift gate stricter than exchange's 30 s |
| D03 | GET /api/v5/account/config, account balance/positions and leverage info | Verify actual account mode, net position mode, isolated margin, trade entitlement and configured leverage; no silent setting changes |
| D04 | GET /api/v5/public/instruments; account-specific instruments where relevant | Verify linear USDT settlement, live state, lotSz/minSz/tickSz, ctVal and currency; validate contract/base conversion; refresh on changes |
| D05 | POST /api/v5/trade/order | Persist immutable intent before send; unique local ID mapped to <=32 alphanumeric clOrdId; short expTime; size in contracts for SWAP, validate lot and tick; both response-level and row-level status |
| D06 | GET /api/v5/trade/order, orders-pending, orders-history; fills and positions | Acknowledgement is not execution. Persist ordId, monotonic accFillSz, terminal states and deduplicate trades. Cancelled orders can have fills. No blind resend on timeout or absence from pending list |
| D07 | Private orders channel | Subscribe before snapshot, buffer events, merge REST snapshots with stream, dedup and recheck conflicts; orders channel has no initial snapshot; loss of continuity blocks entries |
| D08 | POST /api/v5/trade/cancel-order | Acknowledgement only; retain reservation until terminal state and executed quantity reconciled |
| D09 | POST /api/v5/trade/order-algo; algo pending/details/history | Attached TP/SL is not proof of protection of partially filled entry. Verify separate protection for actual exposure; explicit trigger price type and order price; never assume cancel/replace atomic. Block entry on missing protection |
| D10 | Reduce-only exits | Net-mode SWAP, actual position direction and quantity, no position reversal; reconcile after partial fill, reject stale quantity |
| D11 | Rate limits | Place order documented 60/2s per user+instrument, subject to other limits. Shared rate budget across transport paths; separate endpoint policies, backoff only on safe reads; mutation errors require reconciliation |
| D12 | Reconnect and heartbeat | Verify login/subscription acks; reconnect with bounded backoff; mandatory fresh REST reconciliation before enabling entries; no automatic resume following ambiguity |
| D13 | Cancel All After | Treat as cancellation watchdog, not position close or verified stop. Confirm scope/tag semantics and current limits in demo before enabling. Never assume protective orders survive |
| D14 | Funding, fees, borrowing, margin and liquidation | Read actual fee tier, realized bills, positions, mark, maintenance margin and limits; no assumed historical/live spec equivalence. Risk cap is not guaranteed loss cap |
| D15 | Persistent order ledger | SQLite transaction before transmission; no reuse even after terminal exchange state; unknown state remains locked pending reconciliation. Exchange clOrdId uniqueness is scoped to pending orders, not perpetual idempotency |
| D16 | Restart and operator gate | Start paused, reconcile all intents, orders, algo orders, balances, fills, positions and protection; reject unidentified exposure; operator approval required |
## Architecture
Transport and signing -> persistent intent ledger -> REST/WS reconciliation -> risk/protection supervisor -> demo coordinator. Strategies emit signals only. UI and AI cannot bypass supervisor. Existing demo_adapter.py is an offline request builder and ack parser, not a live implementation.
Phase 1 (operator decision): SPOT cash, SPOT MARGIN and linear USDT SWAP in the same release. Separate market-specific sizing, eligibility, borrowing/repayment and protection policies. No order transmission until each market passes demo acceptance. Isolated spot margin unavailable in multi-currency and portfolio margin modes; account-specific capabilities must be queried rather than assumed. Global and EEA demo domains are explicit, not automatically selected.
## Fault injection required
Timeout after accepted order; timeout before acceptance; duplicate/out-of-order WS message; partial fill then cancel; partial fill without confirmed stop; cancel ack without terminal event; reconnect while fills occur; unknown position; changed instrument metadata; rate limiting; clock skew; invalid signature; corrupted checkpoint; duplicate process; loss of public quote; loss of private stream; stop triggered with partial exit; unexpected liquidation event.
## Open points
Actual account jurisdiction/domain, mode, permissions, available instruments, protection behavior in demo, fee/borrow/funding schedules, position tiers, WS limits and cancellation watchdog scope need endpoint-specific checks and demo evidence. No claim of production readiness. Changelog must be revisited before implementation; SBE is outside initial JSON REST/WS scope.

D01–D04 foundation: demo_transport.py supports environment-injected credentials, TLS, no redirects/proxies, allowlisted GET endpoints, signed requests and clock gates. demo_capabilities.py parses account and instrument eligibility for all three markets. Eligibility is provisional, not trading authorization. No network test performed, no CLI integration or secret persistence. Local spacing is single-instance only, not a distributed limiter.
