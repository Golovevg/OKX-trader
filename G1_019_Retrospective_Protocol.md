# G1-019 — retrospective fixed-candidate qualification, phase 1

Base engine 9c5d03e1fb534081c6a6ed5bab6439eb71e9d463; separate research branch, not the physical Mac endurance branch.
The checked-in plan is a preliminary pre-registration for **retrospective scenario validation**, not an untouched holdout. No data has been inspected for these proposed parameters in this phase. A date already elapsed cannot be claimed unseen just because it has not been loaded in this script. Obtain prior-use evidence and reserve a truly independent period before final holdout. Do not bypass the existing per-instrument holdout exclusion, or tune candidates on the eventual holdout.

Four fixed 1H candidates, same basket of BTC/ETH/SOL USDT swaps, same risk limits and starting capital; no adaptive selection or parameter grid. Each run resets capital and evaluates one candidate across the basket. Jan 2024 warmup, Feb–Dec 2024 validation. Six predeclared cost scenarios; baseline is not an approval to trade. No margin spot qualification yet.

Official historical data: https://www.okx.com/historical-data
Source docs: https://www.okx.com/docs-v5/en/
Acquire public archive files outside target Mac during endurance. Preserve raw files and their SHA256, source URLs, download timestamps and normalization logs. No credentials. For each instrument prepare:
- normalized 5m CSV with exact okx_data.FIELDS, ordered, confirmed, no gaps, bounded [archive_start,evaluation_end); aggregate official finer candles deterministically if necessary, never invent bars.
- funding JSON with instrument/start/end/records per funding_alignment.py. Realized rates only.
- independent expected-event calendar JSON (instrument/start/end/expected_times/source). Do not derive calendar by copying the funding rows. Do not assume constant eight-hour intervals.
- specification JSON: instrument, coverage_start, coverage_end (integer UTC ms), historical_status (documented_constant or scenario_only), spec: lot_step, min_lots, base_per_lot, fee, slippage, leverage, maintenance_rate. Do not claim current specs apply historically. Changing specs need new research support or explicit scenario-only assumptions.

Input manifest shape: {"plan_sha256":"<sha256 of g1_019_plan.json>","instruments":{"BTC-USDT-SWAP":{"candles":{"path":"btc.csv","sha256":"...","source":"..."},"funding":{"path":"btc_funding.json","sha256":"...","source":"..."},"calendar":{"path":"btc_calendar.json","sha256":"...","source":"..."},"spec":{"path":"btc_spec.json","sha256":"...","source":"..."}},"ETH-USDT-SWAP":{...},"SOL-USDT-SWAP":{...}}}. Paths relative to manifest, all evidence immutable, outputs elsewhere. Source strings are declarations, not authenticity proof.

Run in separate research environment, clean Git checkout:
    python -m unittest -v test_g1_019_fixed
    python g1_019_fixed.py --manifest /path/inputs/manifest.json --out /path/results/baseline --scenario baseline

Repeat for the other five fixed scenarios without parameter adjustment. Each scenario writes separate raw compressed results and a report only after all four complete and input/code hashes rechecked. Partial output is not acceptance. Independent arithmetic checks reconstruct PF, daily Sharpe, trade counts, cash reconciliation and close-based drawdown from engine output; they do not independently reconstruct fills or intrabar risk, nor verify data authenticity. No actual historical qualification claim even if scenario passes. Final G1-019 closure requires verified data/specs, independent execution reference, sealed holdout protocol, final holdout results and review. No execution APIs, deployment changes, dependencies or changes to accepted engine files.

Pre-registration choices (universe, dates, common timeframe and risk defaults) are proposed, subject to user review before real data evaluation. No historical results yet.
