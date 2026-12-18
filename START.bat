@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
py -3.11 -c "import sys" >nul 2>&1
if errorlevel 1 goto fallback
py -3.11 launcher.py
goto done
:fallback
python launcher.py
:done
if errorlevel 1 pause
popd
