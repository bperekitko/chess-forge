#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077

if [[ ! -x .venv/bin/python ]]; then
  echo "Run bash scripts/install.sh first." >&2
  exit 1
fi

exec .venv/bin/python -m backend "$@"
