@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv || goto fail
.venv\Scripts\python.exe -c "import webview, send2trash" 2>nul || .venv\Scripts\python.exe -m pip install pywebview send2trash || goto fail
.venv\Scripts\python.exe -m PyInstaller --version >nul 2>&1 || .venv\Scripts\python.exe -m pip install pyinstaller || goto fail
.venv\Scripts\python.exe -c "from PIL import Image; Image.Resampling" 2>nul || .venv\Scripts\python.exe -m pip install --upgrade "pillow>=9.1" || goto fail
.venv\Scripts\python.exe make_icon.py || goto fail
if exist build rmdir /s /q build
if exist Kura.spec del /q Kura.spec
.venv\Scripts\python.exe -m PyInstaller --noconsole --onefile --uac-admin --name "Kura" --icon "icon.ico" --add-data "frontend;frontend" main.py || goto fail
rmdir /s /q build
del /q Kura.spec
echo Done: dist\Kura.exe
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
