# Public OKX reference data
Sources: https://www.okx.com/docs-v5/en/ and https://www.okx.com/historical-data . Funding uses realizedRate, not forecast fundingRate. Backward pagination; observed intervals are reported without assuming an eight-hour schedule. Reaching the start is not proof of completeness. REST retention may prevent long-period downloads; use official archives for older data. Instrument snapshots preserve raw fields and observation time; they are not historical contract specifications. No credentials. No funding integration into portfolio yet.

On Mac, from repository root with virtual environment active:

```bash
python okx_reference.py instruments --type SWAP --out data/swap_specs.json
python okx_reference.py instruments --type SPOT --out data/spot_specs.json
python okx_reference.py funding --instrument BTC-USDT-SWAP --start 2026-11-01 --end 2026-12-01 --out data/btc_funding.json
python -m pytest -q
```

Funding returns exit code 2 if pagination cannot reach start. Completeness requires independent reconciliation against official archives. Live API response not tested in container. All tests are synthetic.
