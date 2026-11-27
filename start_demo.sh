#!/usr/bin/env bash
# Ghalogram - start the demo server on macOS / Linux (first run: ~3-5 min to install, then a few seconds).
# Needs Python 3.11 or newer.   Usage:  ./start_demo.sh      (--setup-only: install without starting)
set -e
cd "$(dirname "$0")/software/backend"

PY=""
for c in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || { echo "Python 3.11 or newer is needed: https://www.python.org/downloads/"; exit 1; }

if [ -x .venv/bin/python ]; then VPY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then VPY=.venv/Scripts/python.exe
else
  echo "[1/4] Creating the Python environment..."
  "$PY" -m venv .venv
  if [ -x .venv/bin/python ]; then VPY=.venv/bin/python; else VPY=.venv/Scripts/python.exe; fi
fi
echo "[2/4] Installing the server (first time only takes a few minutes)..."
"$VPY" -m pip install --disable-pip-version-check -q -e ".[vision]"

echo "[3/4] Preparing the database..."
FRESH=""; [ -f dev.db ] || FRESH=1
"$VPY" -m alembic upgrade head
if [ -n "$FRESH" ]; then
  echo "Creating the demo data (accounts, orchards, 12 sealed reports)..."
  "$VPY" -m app.cli seed-demo
  "$VPY" -m app.cli seed-coop-demo
fi
[ "$1" = "--setup-only" ] && exit 0

cat <<'TXT'

[4/4] Ghalogram is running. Open in a browser:
    http://localhost:8000/        home page (growers)
    http://localhost:8000/bo      back-office    login admin@ghalogram.tn
    http://localhost:8000/c       cooperative    login elamal@example.tn
    http://localhost:8000/docs    API
  Password of the demo accounts: printed above ("Demo data created"), also in GETTING_STARTED.md.
  Phone app on the same Wi-Fi: server address = http://<this computer's IP>:8000
  Stop: Ctrl+C.

TXT
exec "$VPY" -m uvicorn app.main:app --host 0.0.0.0 --port 8000
