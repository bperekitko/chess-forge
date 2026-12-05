#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else "ChessForge requires Python 3.12.")'
node -e 'if (process.versions.node.split(".")[0] !== "24") throw new Error("ChessForge requires Node.js 24.")'
[[ "$(npm --version)" == 11.* ]] || { echo "ChessForge requires npm 11." >&2; exit 1; }

python_dependencies_ready=0
if [[ -x .venv/bin/python ]]; then
  .venv/bin/python -m backend --backup-before-update "$@"
else
  python3 -m venv .venv
  .venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements.lock
  .venv/bin/python -m backend --backup-before-update "$@"
  python_dependencies_ready=1
fi

if [[ "$python_dependencies_ready" == 0 ]]; then
  .venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements.lock
fi
npm --prefix frontend ci --engine-strict --no-audit --no-fund
npm --prefix frontend run build
