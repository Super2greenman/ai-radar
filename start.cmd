@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONPATH=backend
if not exist ".venv\Scripts\python.exe" (
  echo Please complete the local setup in README.md.
  pause
  exit /b 1
)
.venv\Scripts\python.exe scripts\init.py || exit /b 1
.venv\Scripts\python.exe -m alembic upgrade head || exit /b 1
echo http://127.0.0.1:8765/  -  APP_SECRET is stored in .env
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --no-access-log
if errorlevel 1 pause
