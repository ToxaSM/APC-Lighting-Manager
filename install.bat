@echo off
cd /d "%~dp0"
py -3.12-64 -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8" || goto fail
if exist .venv\Scripts\python.exe (
 .venv\Scripts\python.exe -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8" || rmdir /s /q .venv
)
if not exist .venv\Scripts\python.exe py -3.12-64 -m venv .venv || goto fail
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt || goto fail
.venv\Scripts\python.exe manager.py --self-test || goto fail
echo Installation OK
pause
exit /b 0
:fail
echo Installation failed. Install Python 3.12 x64 from python.org and retry.
pause
exit /b 1
