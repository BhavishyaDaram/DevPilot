#!/usr/bin/env bash
# One-time setup (macOS/Linux): Python venv + backend deps, .env with a generated JWT secret, frontend deps.
set -euo pipefail
cd "$(dirname "$0")/.."

command -v python3 >/dev/null || { echo "python3 not found. Install Python 3.11+ from https://www.python.org/downloads/"; exit 1; }
python3 - <<'PY'
import sys
if sys.version_info < (3, 11):
    sys.exit(f"Python 3.11+ required, found {sys.version.split()[0]}")
PY
command -v node >/dev/null || { echo "node not found. Install Node.js 20+ from https://nodejs.org/"; exit 1; }

python3 -m venv backend/.venv
# shellcheck disable=SC1091
source backend/.venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  python3 - <<'PY'
import pathlib, secrets
p = pathlib.Path(".env")
p.write_text(p.read_text().replace("JWT_SECRET=", "JWT_SECRET=" + secrets.token_urlsafe(48), 1))
PY
  echo "Created .env with a fresh JWT_SECRET. Now edit .env and add GEMINI_API_KEY and GITHUB_TOKEN."
fi

(cd frontend && npm install)
echo "Setup finished."
