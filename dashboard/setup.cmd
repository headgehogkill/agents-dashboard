@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python is required. Install Python 3.12+ and try again.
  exit /b 1
)
where npm.cmd >nul 2>nul
if errorlevel 1 (
  echo Node.js and npm are required. Install Node.js 20+ and try again.
  exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js 20+ is required. Install it and try again.
  exit /b 1
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 (
  echo Python 3.12 or newer is required.
  exit /b 1
)
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 20 ? 0 : 1)"
if errorlevel 1 (
  echo Node.js 20 or newer is required.
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  python -m venv backend\.venv
  if errorlevel 1 exit /b 1
)

call backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 exit /b 1

call npm.cmd --prefix frontend ci
if errorlevel 1 exit /b 1

call npm.cmd --prefix frontend run build
if errorlevel 1 exit /b 1

echo.
echo Installation complete. Run start.cmd and open http://127.0.0.1:8000
