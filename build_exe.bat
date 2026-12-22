@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 py -3.12-64 -m venv .venv || goto fail
)
.venv\Scripts\python.exe -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8" || goto fail
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt pyinstaller==6.16.0 || goto fail
.venv\Scripts\python.exe manager.py --self-test || goto fail
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name APC_Lighting_Manager --icon apc.ico --add-data "apc.ico;." --hidden-import mido.backends.rtmidi --hidden-import rtmidi --hidden-import pystray._win32 manager.py || goto fail
if not exist dist\APC_Lighting_Manager.exe goto fail
echo Build OK: dist\APC_Lighting_Manager.exe
pause
exit /b 0
:fail
echo Build failed. Verify Python 3.12 x64 and internet access.
pause
exit /b 1
