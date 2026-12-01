@echo off
rem Runs Arma 3 Mod Organizer from source. Creates .venv on first run.
cd /d "%~dp0"
if exist .venv\Scripts\pythonw.exe goto run

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3.10 or newer is required: https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Setting up .venv (first run only)...
%PY% -m venv .venv || goto fail
.venv\Scripts\python -m pip install -r requirements.txt || goto fail

:run
start "" .venv\Scripts\pythonw -m a3mo %*
exit /b 0

:fail
echo Setup failed. Delete the .venv folder and try again.
if exist .venv rmdir /s /q .venv
pause
exit /b 1
