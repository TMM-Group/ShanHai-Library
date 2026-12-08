@echo off
setlocal
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto use_py
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto use_python
echo Python 3.10 or newer is required. Install Python for Windows and reopen this launcher.
exit /b 1
:use_py
py -3 "%~dp0shanhai.py" %*
exit /b %errorlevel%
:use_python
python "%~dp0shanhai.py" %*
exit /b %errorlevel%
