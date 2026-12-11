FROM node:22-alpine@sha256:2dcba0c1231f6aeb65339ab6c76a46f4c1e5f697de5a48243abdcbf50edbc498 AS build
WORKDIR /src
COPY ui/package.json ui/package-lock.json ui/tsconfig.json ui/index.html ./
COPY ui/src ./src
RUN npm ci --no-audit --no-fund && npm run build
FROM python:3.12-alpine@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612
RUN apk info -vv | sort > /usr/local/share/okx-os-packages.txt
WORKDIR /app
COPY ui/requirements.txt .
RUN pip install --require-hashes --only-binary=:all: --no-cache-dir -r requirements.txt
COPY ui/backend.py ui/trading_config.py ui/strategy_catalog.py ui/combinations.py ui/experiments.py ui/portfolios.py ui/terminal.py ui/monitor.py ui/research_jobs.py ui/parameter_grid.py ui/result_analysis.py ui/portfolio_analysis.py ui/evaluation_jobs.py ui/operational_reports.py portfolio_optimizer.py history_import.py evaluation_protocol.py strategies.py research_cli.py okx_data.py okx_reference.py portfolio.py portfolio_v3.py margin_accounting.py portfolio_walkforward_v3.py multiframe.py combination_math.py funding_alignment.py risk_engine.py demo_adapter.py ./
COPY --from=build /src/dist ./dist
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN mkdir -p /ui-state && chown 10001:10001 /ui-state
USER 10001:10001
EXPOSE 8080
CMD ["uvicorn","backend:app","--host","0.0.0.0","--port","8080"]
