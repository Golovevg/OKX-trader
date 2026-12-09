# Research state persistence, v1
PostgreSQL schema and adapter for immutable, content-addressed scenario results, research-only paused state, optimistic revision checks and atomic audit entries. The pause state is not yet wired to an execution process. No live/demo orders or exchange credentials supported. SQL migration uses a transaction advisory lock; only run against a dedicated research database.

Install optional dependency on Mac: `.venv/bin/python -m pip install 'psycopg[binary]>=3.2,<4'`. Provision a dedicated PostgreSQL database and limited role first. Set `OKX_RESEARCH_DSN` locally (never commit credentials). Run `python state_store.py init`, `python state_store.py status`, `python state_store.py import-result --result logs/research.json`.

Tests use mocked DB-API calls, not an actual PostgreSQL instance; server and psycopg are absent in the container. SQL migration and concurrent transaction behavior require integration testing on a real PostgreSQL server. No secret values stored. Next: read-only local dashboard, order lifecycle simulator, demo adapter, Telegram/AI, launchd.
