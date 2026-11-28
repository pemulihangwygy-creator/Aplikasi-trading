#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cleanup() {
  trap - SIGINT SIGTERM EXIT
  kill 0 2>/dev/null || true
}
trap cleanup SIGINT SIGTERM EXIT

echo "[AetherQuant] Starting FastAPI Quant & Execution Engine on :8000..."
(
  cd "$ROOT_DIR/backend"
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
) &

echo "[AetherQuant] Starting React Trading Terminal on :5173..."
(
  cd "$ROOT_DIR/frontend"
  npm run dev -- --host 0.0.0.0 --port 5173
) &

wait
