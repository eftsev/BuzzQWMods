@echo off
setlocal
title Character Roster Expansion - build from your own games
cd /d "%~dp0"
set "PY=%~dp0env\Scripts\python.exe"
if exist "%PY%" goto packages
set "BASEPY=%~dp0..\..\build-files\toolenv\Scripts\python.exe"
if not exist "%BASEPY%" (
  echo This folder belongs in BuzzPrepare\addons\, and BuzzPrepare must have prepared your game first.
  goto failed
)
echo Setting up, only needed the first time...
"%BASEPY%" -m venv "%~dp0env" || goto failed
:packages
"%PY%" -c "import numpy, scipy, PIL" >nul 2>nul && goto build
"%PY%" -m pip install --disable-pip-version-check -r "%~dp0builder\requirements.txt" || goto failed
:build
"%PY%" "%~dp0builder\build.py" %*
if errorlevel 1 goto failed
echo.
echo Done. Now open the Mod Manager: Configure, choose the same 3 games, Save ^& Build, switch the mod ON.
if not defined ROSTER_NOPAUSE pause
exit /b 0
:failed
echo.
echo Nothing was changed in your game.
if not defined ROSTER_NOPAUSE pause
exit /b 1
