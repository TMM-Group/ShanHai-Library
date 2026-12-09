@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 goto use_python
py -3 "%~dp0shanhai.py" open
goto done
:use_python
python "%~dp0shanhai.py" open
:done
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
