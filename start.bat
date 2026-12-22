@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    py -3 -m venv .venv || python -m venv .venv || goto :fail
)
.venv\Scripts\python.exe -c "import sys; sys.exit(sys.version_info < (3, 12))" || (echo Python 3.12+ required & goto :fail)
.venv\Scripts\python.exe -c "import webview, send2trash" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :fail
.venv\Scripts\python.exe main.py || goto :fail
exit /b 0
:fail
pause
exit /b 1
