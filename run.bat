@echo off
rem VotolStudio launcher for Windows: double-click this file.
rem First run creates a private Python environment in .venv and installs PyQt6 + pyserial.
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto run
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY ( where python >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo Python 3 was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
echo First run: preparing VotolStudio, this takes a minute...
%PY% -m venv .venv || ( pause & exit /b 1 )
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || ( pause & exit /b 1 )
:run
start "" ".venv\Scripts\pythonw.exe" main.py %*
