#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo 'Install Python 3.11 or newer, then rerun.' >&2; exit 1
fi
"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
if [[ ! -x .venv/bin/python ]]; then "$PYTHON_BIN" -m venv .venv; fi
.venv/bin/python -c 'import sys; assert sys.version_info >= (3,11)'
mkdir -p data logs
.venv/bin/python -m unittest discover -v
printf '\nOffline research environment ready. No exchange keys or trading services installed.\n'
