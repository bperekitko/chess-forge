#!/usr/bin/env bash
set -euo pipefail

data_dir="$(mktemp -d)"
pid=""
cleanup() {
  if [[ -n "$pid" ]]; then
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" || true
  fi
  rm -rf -- "$data_dir"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

bash "$(dirname "${BASH_SOURCE[0]}")/launch.sh" --data-dir "$data_dir" --port "${1:-18765}" &
pid=$!
wait "$pid"
