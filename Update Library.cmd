@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
call "%~dp0run-python.cmd" update
set "result=%errorlevel%"
pause
exit /b %result%
