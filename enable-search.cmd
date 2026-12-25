@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 goto use_python
py -3 -m pip install -r "%~dp0requirements-search.txt"
goto done
:use_python
python -m pip install -r "%~dp0requirements-search.txt"
:done
set "result=%errorlevel%"
if "%result%"=="0" echo Ready. Open the library to index PDFs.
pause
exit /b %result%
