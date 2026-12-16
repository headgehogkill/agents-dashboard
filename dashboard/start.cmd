@echo off
setlocal
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
  echo Python environment is missing. Run setup.cmd first.
  exit /b 1
)
if not exist "frontend\dist\index.html" (
  echo Frontend is missing. Run setup.cmd first.
  exit /b 1
)

if "%DASHBOARD_PORT%"=="" set DASHBOARD_PORT=8000
cd backend
echo Agents dashboard: http://127.0.0.1:%DASHBOARD_PORT%
call .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port %DASHBOARD_PORT%
