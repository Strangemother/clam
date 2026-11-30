@echo off
setlocal
pushd "%~dp0" || exit /b 1
python "%~dp0quick_install.py" ui/app.py %*
set "exit_code=%errorlevel%"
popd
exit /b %exit_code%
