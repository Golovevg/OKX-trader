FROM node:22-bookworm-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS build
COPY docker/security/node.txt /tmp/os-security-packages.txt
RUN apt-get update \
 && xargs -r apt-get install -y --no-install-recommends < /tmp/os-security-packages.txt \
 && dpkg-query -W -f='${Package}=${Version}\n' | sort > /usr/local/share/okx-os-packages.txt \
 && rm -rf /var/lib/apt/lists/* /tmp/os-security-packages.txt
WORKDIR /src
COPY ui/package.json ui/package-lock.json ui/tsconfig.json ui/index.html ./
COPY ui/src ./src
RUN npm ci --no-audit --no-fund && npm run build
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY docker/security/python.txt /tmp/os-security-packages.txt
RUN apt-get update \
 && xargs -r apt-get install -y --no-install-recommends < /tmp/os-security-packages.txt \
 && dpkg-query -W -f='${Package}=${Version}\n' | sort > /usr/local/share/okx-os-packages.txt \
 && rm -rf /var/lib/apt/lists/* /tmp/os-security-packages.txt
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
