#!/bin/bash
set -eu
# Nhiệm vụ: chạy frontend/backend local. Input: .env đã cấu hình. Output: hai server, Ctrl+C để dừng.
LENS_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LENS_BACKEND_PID=""
LENS_FRONTEND_PID=""
cleanup() {
  # Nhiệm vụ: dừng đúng process của script. Input: PID đã ghi. Output: không để server mồ côi.
  if [ -n "$LENS_BACKEND_PID" ]; then kill "$LENS_BACKEND_PID" 2>/dev/null || true; fi
  if [ -n "$LENS_FRONTEND_PID" ]; then kill "$LENS_FRONTEND_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
if [ ! -x "$LENS_ROOT/backend/.venv/bin/uvicorn" ] || [ ! -f "$LENS_ROOT/frontend/node_modules/vite/bin/vite.js" ]; then
  echo 'Chưa có dependencies. Xem README.md để cài đặt.'
  exit 1
fi
(cd "$LENS_ROOT/backend" && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) &
LENS_BACKEND_PID=$!
(cd "$LENS_ROOT/frontend" && exec node node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort) &
LENS_FRONTEND_PID=$!
echo 'Lens: http://127.0.0.1:5173 — Ctrl+C để dừng cả hai server.'
while kill -0 "$LENS_BACKEND_PID" 2>/dev/null && kill -0 "$LENS_FRONTEND_PID" 2>/dev/null; do sleep 1; done
exit 1
