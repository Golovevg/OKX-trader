FROM node:22-bookworm-slim AS build
WORKDIR /src
COPY ui/package.json ui/tsconfig.json ui/index.html ./
COPY ui/src ./src
RUN npm install --no-audit --no-fund && npm run build
FROM python:3.12-slim
WORKDIR /app
COPY ui/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ui/backend.py ui/strategy_catalog.py ui/combinations.py ui/experiments.py ui/portfolios.py ui/terminal.py ui/monitor.py strategies.py ./
COPY --from=build /src/dist ./dist
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN mkdir -p /ui-state && chown 10001:10001 /ui-state
USER 10001:10001
EXPOSE 8080
CMD ["uvicorn","backend:app","--host","0.0.0.0","--port","8080"]
