@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
call "%~dp0run-python.cmd" open
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
