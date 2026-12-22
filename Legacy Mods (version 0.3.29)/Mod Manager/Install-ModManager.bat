@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Buzz Mod Manager - install
rem Put this file, Uninstall-ModManager.bat and the ModManager-Setup folder in your BuzzPrepare folder
rem (the one with BuzzQuestionStudio.exe), then run it. It:
rem   - adds BuzzModManager.exe and an empty "addons" folder (mods go in addons\<mod name>\),
rem   - adds "Mod manager..." to Question Studio's ... menu (the original Studio is kept as a backup).
rem The game and its files are not touched.

set "TARGET=%~dp0"
if "%TARGET:~-1%"=="\" set "TARGET=%TARGET:~0,-1%"
set "SETUP=%TARGET%\ModManager-Setup"
if not exist "%SETUP%\BuzzModManager.exe" goto :nopayload
if not exist "%TARGET%\Qt6Widgets.dll" goto :notproject
if not exist "%TARGET%\BuzzQuestionStudio.exe" goto :notproject

echo Installing Buzz Mod Manager in:
echo   %TARGET%
echo.
copy /y "%SETUP%\BuzzModManager.exe" "%TARGET%\BuzzModManager.exe" >nul
if errorlevel 1 goto :inuse_mm
if not exist "%TARGET%\addons" mkdir "%TARGET%\addons"
echo [OK] BuzzModManager.exe
echo [OK] addons folder (put mod folders in it)

rem ---- Question Studio menu entry (and the Studio parts of mods, shown while a mod is on)
findstr /m /c:"openModManager" "%TARGET%\BuzzQuestionStudio.exe" >nul 2>nul
if not errorlevel 1 goto :studio_has_entry
set "HASH="
for /f "skip=1 delims=" %%H in ('certutil -hashfile "%TARGET%\BuzzQuestionStudio.exe" SHA256') do if not defined HASH set "HASH=%%H"
set "HASH=%HASH: =%"
if not exist "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" goto :studio_unknown
rem This Studio has no menu entry, so it is an original release (e.g. after a BuzzSetup update): back it up,
rem replacing an older original kept by an earlier install.
copy /y "%TARGET%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe.before-modmanager" >nul
copy /y "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe" >nul
if errorlevel 1 goto :inuse_studio
echo [OK] Question Studio: "Mod manager..." added to the ... menu
echo      (original kept as BuzzQuestionStudio.exe.before-modmanager)
goto :done
:studio_has_entry
rem An earlier Mod Manager's Studio: update it to this version's (same original, newer build).
if not exist "%TARGET%\BuzzQuestionStudio.exe.before-modmanager" goto :studio_kept
set "HASH="
for /f "skip=1 delims=" %%H in ('certutil -hashfile "%TARGET%\BuzzQuestionStudio.exe.before-modmanager" SHA256') do if not defined HASH set "HASH=%%H"
set "HASH=%HASH: =%"
if not exist "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" goto :studio_kept
fc /b "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe" >nul 2>nul
if not errorlevel 1 goto :studio_kept
copy /y "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe" >nul
if errorlevel 1 goto :inuse_studio
echo [OK] Question Studio updated to this Mod Manager's version
goto :done
:studio_kept
echo [OK] Question Studio already has "Mod manager..." in its ... menu
goto :done
:studio_unknown
echo [!!] This Question Studio version isn't one the installer knows, so its menu was left as it is.
echo      Start the Mod Manager with BuzzModManager.exe instead.
goto :done

:done
echo.
echo Done. Open Question Studio, click ... and choose "Mod manager...",
echo or start BuzzModManager.exe in this folder.
echo To remove everything again, run Uninstall-ModManager.bat.
goto :end

:nopayload
echo The ModManager-Setup folder is missing next to this file.
echo Copy Install-ModManager.bat, Uninstall-ModManager.bat AND the ModManager-Setup folder into your
echo BuzzPrepare folder, then run Install-ModManager.bat from there.
goto :end
:notproject
echo This file must be run from your BuzzPrepare folder (the one with BuzzQuestionStudio.exe).
echo It is now in:
echo   %TARGET%
goto :end
:inuse_mm
echo Can't copy BuzzModManager.exe: close the Mod Manager and try again.
goto :end
:inuse_studio
echo Can't update BuzzQuestionStudio.exe: close Question Studio and try again.
:end
echo.
pause
endlocal
