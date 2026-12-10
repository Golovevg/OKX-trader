#!/usr/bin/env bash
# Explicitly deploy only isolated research UI and worker. Never touches other projects.
set -euo pipefail
cd "$(dirname "$0")/.."
case "$(uname -m)" in
  x86_64) export OKX_UI_PLATFORM=linux/amd64 ;;
  arm64|aarch64) export OKX_UI_PLATFORM=linux/arm64 ;;
  *) echo "Unsupported CPU" >&2; exit 1 ;;
esac
docker info >/dev/null
docker compose version
mkdir -p workspace/paper_state workspace/data/history_2y workspace/research_inputs
docker compose -f ui/compose.yaml --profile ui --profile worker config --quiet
docker compose -f ui/compose.yaml --profile ui build ui
docker compose -f ui/compose.yaml --profile ui --profile worker up -d ui worker
docker compose -f ui/compose.yaml --profile ui --profile worker ps
for i in {1..30}; do
  if curl -fsS http://127.0.0.1:8766/api/health; then echo; exit 0; fi
  sleep 1
done
echo "Research UI health check failed" >&2
exit 1
