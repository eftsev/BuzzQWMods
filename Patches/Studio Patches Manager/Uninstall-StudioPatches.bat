@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Studio Patches Manager - uninstall
rem Run from your BuzzPrepare folder. It:
rem   - turns every patch off,
rem   - removes "Studio patches..." from Question Studio (restores the original Studio),
rem   - removes StudioPatchesManager.exe.
rem The patches folder (your patches) is kept unless you choose to delete it.

set "TARGET=%~dp0"
if "%TARGET:~-1%"=="\" set "TARGET=%TARGET:~0,-1%"
if not exist "%TARGET%\StudioPatchesManager.exe" goto :notinstalled

echo Removing Studio Patches Manager from:
echo   %TARGET%
echo.
choice /c YN /m "Continue"
if errorlevel 2 goto :end

rem ---- 1. patches off
"%TARGET%\StudioPatchesManager.exe" --project "%TARGET%" --turn-off-all
if errorlevel 1 goto :patchesfailed
echo [OK] All patches are off

rem ---- 2. Question Studio
if not exist "%TARGET%\BuzzQuestionStudio.exe.before-studiopatches" goto :nostudiobackup
copy /y "%TARGET%\BuzzQuestionStudio.exe.before-studiopatches" "%TARGET%\BuzzQuestionStudio.exe" >nul
if errorlevel 1 goto :inuse_studio
del /q "%TARGET%\BuzzQuestionStudio.exe.before-studiopatches"
echo [OK] Question Studio restored ("Studio patches..." removed from the ... menu)
goto :removeexe
:nostudiobackup
echo [--] Question Studio wasn't changed by the installer; left as it is.

:removeexe
del /q "%TARGET%\StudioPatchesManager.exe"
if exist "%TARGET%\StudioPatchesManager.exe" goto :inuse_mgr
echo [OK] StudioPatchesManager.exe removed

rem ---- 3. patches folder
if not exist "%TARGET%\patches" goto :done
echo.
echo The patches folder holds your patches.
choice /c YN /m "Delete the patches folder too"
if errorlevel 2 goto :keptpatches
rmdir /s /q "%TARGET%\patches"
echo [OK] patches folder deleted
goto :done
:keptpatches
echo [--] patches folder kept
:done
echo.
echo Done. Run Install-StudioPatches.bat to install it again.
goto :end

:notinstalled
echo Studio Patches Manager isn't installed in this folder:
echo   %TARGET%
goto :end
:patchesfailed
echo.
echo A patch couldn't be turned off (see the message), so nothing was removed.
echo Check that patches\patches.json isn't read-only and try again.
goto :end
:inuse_studio
echo Can't restore BuzzQuestionStudio.exe: close Question Studio and run this again.
goto :end
:inuse_mgr
echo Can't remove StudioPatchesManager.exe: close the Studio Patches Manager and run this again.
:end
echo.
pause
endlocal
