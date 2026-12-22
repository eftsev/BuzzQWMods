@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Studio Patches Manager - install
rem Put this file, Uninstall-StudioPatches.bat and the StudioPatches-Setup folder in your BuzzPrepare folder
rem (the one with BuzzQuestionStudio.exe), then run it. It:
rem   - adds StudioPatchesManager.exe and an empty "patches" folder (patches go in patches\<patch name>\),
rem   - adds "Studio patches..." to Question Studio's ... menu (the original Studio is kept as a backup).
rem The game and its files are not touched. Game add-ons (.buzzmod) go in Studio's own window for them.

set "TARGET=%~dp0"
if "%TARGET:~-1%"=="\" set "TARGET=%TARGET:~0,-1%"
set "SETUP=%TARGET%\StudioPatches-Setup"
if not exist "%SETUP%\StudioPatchesManager.exe" goto :nopayload
if not exist "%TARGET%\Qt6Widgets.dll" goto :notproject
if not exist "%TARGET%\BuzzQuestionStudio.exe" goto :notproject

echo Installing Studio Patches Manager in:
echo   %TARGET%
echo.
copy /y "%SETUP%\StudioPatchesManager.exe" "%TARGET%\StudioPatchesManager.exe" >nul
if errorlevel 1 goto :inuse_mgr
if not exist "%TARGET%\patches" mkdir "%TARGET%\patches"
echo [OK] StudioPatchesManager.exe
echo [OK] patches folder (put patch folders in it)

rem ---- Question Studio menu entry (and the tools of patches, shown while a patch is on)
findstr /m /c:"openStudioPatches" "%TARGET%\BuzzQuestionStudio.exe" >nul 2>nul
if not errorlevel 1 goto :studio_has_entry
set "HASH="
for /f "skip=1 delims=" %%H in ('certutil -hashfile "%TARGET%\BuzzQuestionStudio.exe" SHA256') do if not defined HASH set "HASH=%%H"
set "HASH=%HASH: =%"
if not exist "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" goto :studio_unknown
rem This Studio has no menu entry, so it is an original release (e.g. after a BuzzSetup update): back it up,
rem replacing an older original kept by an earlier install.
copy /y "%TARGET%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe.before-studiopatches" >nul
if errorlevel 1 goto :nobackup
copy /y "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe" >nul
if errorlevel 1 goto :inuse_studio
echo [OK] Question Studio: "Studio patches..." added to the ... menu
echo      (original kept as BuzzQuestionStudio.exe.before-studiopatches)
goto :done
:studio_has_entry
rem An earlier Studio Patches Manager's Studio: update it to this version's (same original, newer build).
if not exist "%TARGET%\BuzzQuestionStudio.exe.before-studiopatches" goto :studio_kept
set "HASH="
for /f "skip=1 delims=" %%H in ('certutil -hashfile "%TARGET%\BuzzQuestionStudio.exe.before-studiopatches" SHA256') do if not defined HASH set "HASH=%%H"
set "HASH=%HASH: =%"
if not exist "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" goto :studio_kept
fc /b "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe" >nul 2>nul
if not errorlevel 1 goto :studio_kept
copy /y "%SETUP%\studio\%HASH%\BuzzQuestionStudio.exe" "%TARGET%\BuzzQuestionStudio.exe" >nul
if errorlevel 1 goto :inuse_studio
echo [OK] Question Studio updated to this Studio Patches Manager's version
goto :done
:studio_kept
echo [OK] Question Studio already has "Studio patches..." in its ... menu
goto :done
:studio_unknown
echo [!!] This Question Studio version isn't one the installer knows, so its menu was left as it is.
echo      Start the Studio Patches Manager with StudioPatchesManager.exe instead.
goto :done

:done
echo.
echo Done. Open Question Studio, click ... and choose "Studio patches...",
echo or start StudioPatchesManager.exe in this folder.
echo To remove everything again, run Uninstall-StudioPatches.bat.
goto :end

:nopayload
echo The StudioPatches-Setup folder is missing next to this file.
echo Copy Install-StudioPatches.bat, Uninstall-StudioPatches.bat AND the StudioPatches-Setup folder into your
echo BuzzPrepare folder, then run Install-StudioPatches.bat from there.
goto :end
:notproject
echo This file must be run from your BuzzPrepare folder (the one with BuzzQuestionStudio.exe).
echo It is now in:
echo   %TARGET%
goto :end
:inuse_mgr
echo Can't copy StudioPatchesManager.exe: close the Studio Patches Manager and try again.
goto :end
:nobackup
echo Can't save a backup of BuzzQuestionStudio.exe, so it was left as it is.
goto :end
:inuse_studio
echo Can't update BuzzQuestionStudio.exe: close Question Studio and try again.
:end
echo.
pause
endlocal
