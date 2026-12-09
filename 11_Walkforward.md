# Walk-forward research (2026-12-09)
Single instrument, one timeframe, rolling train/test, nonoverlapping test windows. Candidate selection uses only training returns, rejects halted/nonpositive/low-trade candidates, breaks ties by lower drawdown then grid order. No eligible candidate means no trade. Indicators warm up on preceding history; each fold starts flat and closes at its end. No compounded portfolio equity, no independent final holdout, no historical contract rounding or exact funding; costs are explicitly conditional. Freeze grid before inspecting OOS results. Reserve a separate untouched final period for later validation.

## Intel Mac
```sh
git clone https://github.com/Golovevg/OKX-trader.git
cd OKX-trader
bash setup_macos.sh
source .venv/bin/activate
python okx_data.py --instrument BTC-USDT-SWAP --bar 5m --start 2026-01-01 --end 2026-07-01 --out data/btc.csv
python walkforward.py --candles data/btc.csv --bar 5m --grid research_grid.json --train 8640 --test 2880 --warmup 1000 --market swap --fee 0.0005 --slippage 0.0005 --carry-per-bar 0 --out logs/btc-research.json
```
Only run research if downloader exits 0 and quality JSON says complete. Dates UTC. Fees/slippage/zero carry are hypothetical scenarios, not verified account fees or funding. Public API availability on Mac not yet tested. The CLI records input and source hashes, configuration, per-fold scores and OOS trades/equity. No keys required.
