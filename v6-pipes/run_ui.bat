@echo off
setlocal
if not exist "%~dp0env\Scripts\python.exe" (
    echo Environment not found. Run python "%~dp0quick_install.py" first.
    exit /b 1
)
pushd "%~dp0" || exit /b 1
"%~dp0env\Scripts\python.exe" "%~dp0ui\app.py" %*
set "exit_code=%errorlevel%"
popd
exit /b %exit_code%
