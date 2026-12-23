@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failed
)
if not exist ".venv\matchlens-requirements.txt" goto install
fc /b "requirements.txt" ".venv\matchlens-requirements.txt" >nul
if not errorlevel 1 goto launch
:install
echo Installing Matchlens dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt ".venv\matchlens-requirements.txt" >nul
:launch
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python and the error above. For installation, connect to the internet.
pause
exit /b 1
