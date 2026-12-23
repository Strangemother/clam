@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3-64 -m venv .venv
    if errorlevel 1 goto fail
)
set "PY=.venv\Scripts\python.exe"
set "DLL=C:\dev\clam\sunaudio\sunvox_lib-2.1.4d\sunvox_lib\sunvox_lib\windows\lib_x86_64\sunvox.dll"
if not exist "%DLL%" (
    echo Downloading SunVox library...
    powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $zip=Join-Path $env:TEMP 'clam-sunvox-2.0e.zip'; Invoke-WebRequest 'https://warmplace.ru/soft/sunvox/sunvox_lib-2.0e.zip' -OutFile $zip; Expand-Archive -LiteralPath $zip -DestinationPath (Get-Location) -Force; Remove-Item $zip"
    if errorlevel 1 goto fail
)
if not exist "%DLL%" (
    echo SunVox DLL not found at %DLL%.
    goto fail
)
"%PY%" -c "import tkinter, ctypes; import struct; assert struct.calcsize('P') == 8"
if errorlevel 1 goto fail
"%PY%" keyboard_demo.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or playback failed. Check the error above.
pause
exit /b 1
