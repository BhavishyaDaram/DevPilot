#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
source backend/.venv/bin/activate
cd backend
exec uvicorn app.main:app_factory --factory --host 127.0.0.1 --port 8000 "$@"
