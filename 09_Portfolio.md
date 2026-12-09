# R04/R05 — portfolio integration v0.1, 2026-12-09
Existing 38 tests reproduced in container. New module portfolio.py and 12 synthetic tests. One shared cash/equity balance, risk gate reservations, lot rounding, group and gross limits, same-instrument position uniqueness, deterministic alphabetical order, prior-bar signals, gap/stop handling, explicit carry/fees/slippage, drawdown halt, realized trade accounting. Multiple strategies per instrument: conflicting nonzero signals flatten, same-side signals choose largest stop distance. Zero targets abstain from consensus; this is a preliminary hypothesis. Stops are anchored to unadjusted opening price; gate accounts for execution slippage. Existing exposures use residual risk from current mark to stop. Orders are modeled as synchronous full fills, reservations resolved only inside offline simulation. No exchange access.

## Example (synthetic only)
```python
from decimal import Decimal as D
from portfolio import Series, Instrument, simulate_portfolio
from strategies import signals
from test_strategies import rows
r = rows([100 + i * .2 for i in range(250)])
spec = Instrument('swap','crypto',D('.0001'),D('.0001'),D('1'),D('.001'),D('.001'),D('3'))
s = Series(spec,r,{k:signals(r,k) for k in ('donchian','ema_trend','pullback','momentum')},[0]*len(r))
result = simulate_portfolio({'SYNTHETIC-A':s,'SYNTHETIC-B':s},'5m')
print(result['final'],result['max_dd'])
```

All costs/specs in this example are hypothetical. Every portfolio result is flagged conditional. Data grids must be complete, identical and single-timeframe. No cross-timeframe alignment, historical specification changes, inverse contracts, mark price, maintenance margin, liquidation, exact funding timestamps, partial fills, trailing stops, price tick rounding, dynamic correlation or live persistence. OHLC adverse extremes for surviving positions are combined as a conservative simultaneous stress scenario; actual intrabar sequence is unknown and true drawdown may differ. Gap losses may exceed 15%. Borrow cost is simplified. No Sharpe/expectancy R yet. Group mapping and default risk limits are preliminary. Alphabetical priority and consensus require research, not live approval. Existing single-instrument modules left unchanged.

## Next
Real market-data audit and archive loader, timestamped costs/specs, multi-timeframe event clock, optimizer with chronological splits and out-of-sample testing. No trading keys or real orders.
