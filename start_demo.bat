@echo off
rem Ghalogram - start the demo server on Windows (first run: ~3-5 min to install, then a few seconds).
rem Needs Python 3.11 or newer (https://www.python.org/downloads/ - tick "Add python.exe to PATH").
rem Usage: double-click this file, or run  start_demo.bat  (add --setup-only to install without starting).
setlocal
chcp 65001 >nul
cd /d "%~dp0software\backend"

set PY=
where py >nul 2>nul && (py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set PY=py -3)
if not defined PY (python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set PY=python)
if not defined PY (
  echo Python 3.11 or newer is needed: https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist .venv\Scripts\python.exe (
  echo [1/4] Creating the Python environment...
  %PY% -m venv .venv || goto :error
)
echo [2/4] Installing the server ^(first time only takes a few minutes^)...
.venv\Scripts\python -m pip install --disable-pip-version-check -q -e ".[vision]" || goto :error

echo [3/4] Preparing the database...
set FRESH=
if not exist dev.db set FRESH=1
.venv\Scripts\python -m alembic upgrade head || goto :error
if defined FRESH (
  echo Creating the demo data ^(accounts, orchards, 12 sealed reports^)...
  .venv\Scripts\python -m app.cli seed-demo || goto :error
  .venv\Scripts\python -m app.cli seed-coop-demo || goto :error
)
if "%1"=="--setup-only" exit /b 0

echo.
echo [4/4] Ghalogram is running. Open in a browser:
echo     http://localhost:8000/        home page ^(growers^)
echo     http://localhost:8000/bo      back-office    login admin@ghalogram.tn
echo     http://localhost:8000/c       cooperative    login elamal@example.tn
echo     http://localhost:8000/docs    API
echo   Password of the demo accounts: printed above ("Demo data created"), also in GETTING_STARTED.md.
echo   Phone app on the same Wi-Fi: server address = http://^<this PC's IP^>:8000 ^(ipconfig^)
echo   Stop: close this window or Ctrl+C.
echo.
.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
exit /b 0

:error
echo.
echo Something failed above. See GETTING_STARTED.md, section "If something goes wrong".
pause
exit /b 1
