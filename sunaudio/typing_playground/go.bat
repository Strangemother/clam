@echo off
setlocal
cd /d "%~dp0"
if not exist "..\.venv\Scripts\python.exe" (
 py -3-64 -m venv ..\.venv
 if errorlevel 1 goto fail
)
set "PY=..\.venv\Scripts\python.exe"
"%PY%" -c "import flask" 2>nul
if errorlevel 1 (
 "%PY%" -m pip install flask
 if errorlevel 1 goto fail
)
echo Open http://127.0.0.1:8766
"%PY%" server.py
if errorlevel 1 goto fail
exit /b 0
:fail
pause
exit /b 1
