# Read-only research dashboard
Run on Mac from the project directory after setup:

```
.venv/bin/python -m pip install 'streamlit>=1.40,<2'
.venv/bin/python -m streamlit run dashboard.py --server.address 127.0.0.1 --server.headless true
```

Select a JSON result in logs/. Displays final capital, return, drawdown, daily Sharpe, equity curve, fold selection and original warnings. No account access, orders, DB writes or remote control. Streamlit and browser rendering not verified in the container; tests exercise the data layer only. Do not bind to a public interface without authentication.
