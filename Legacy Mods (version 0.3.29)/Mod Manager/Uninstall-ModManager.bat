@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Buzz Mod Manager - uninstall
rem Run from your BuzzPrepare folder. It:
rem   - turns every mod off first (the game's original files are put back),
rem   - removes "Mod manager..." from Question Studio (restores the original Studio),
rem   - removes BuzzModManager.exe.
rem The addons folder (your mods and what they built) is kept unless you choose to delete it.

set "TARGET=%~dp0"
if "%TARGET:~-1%"=="\" set "TARGET=%TARGET:~0,-1%"
if not exist "%TARGET%\BuzzModManager.exe" goto :notinstalled

echo Removing Buzz Mod Manager from:
echo   %TARGET%
echo.
choice /c YN /m "Continue"
if errorlevel 2 goto :end

rem ---- 1. mods off, so the game is back to its original files
echo Turning mods off...
"%TARGET%\BuzzModManager.exe" --project "%TARGET%" --turn-off-all
if errorlevel 1 goto :modsfailed
echo [OK] All mods are off; the game's original files are in place.

rem ---- 2. Question Studio
if not exist "%TARGET%\BuzzQuestionStudio.exe.before-modmanager" goto :nostudiobackup
copy /y "%TARGET%\BuzzQuestionStudio.exe.before-modmanager" "%TARGET%\BuzzQuestionStudio.exe" >nul
if errorlevel 1 goto :inuse_studio
del /q "%TARGET%\BuzzQuestionStudio.exe.before-modmanager"
echo [OK] Question Studio restored ("Mod manager..." removed from the ... menu)
goto :removeexe
:nostudiobackup
echo [--] Question Studio wasn't changed by the installer; left as it is.

:removeexe
del /q "%TARGET%\BuzzModManager.exe"
if exist "%TARGET%\BuzzModManager.exe" goto :inuse_mm
echo [OK] BuzzModManager.exe removed

rem ---- 3. addons folder
if not exist "%TARGET%\addons" goto :done
echo.
echo The addons folder holds your mods and the files they built.
choice /c YN /m "Delete the addons folder too"
if errorlevel 2 goto :keptaddons
rmdir /s /q "%TARGET%\addons"
echo [OK] addons folder deleted
goto :done
:keptaddons
echo [--] addons folder kept
:done
echo.
echo Done. Run Install-ModManager.bat to install it again.
goto :end

:notinstalled
echo Buzz Mod Manager isn't installed in this folder:
echo   %TARGET%
goto :end
:modsfailed
echo.
echo A mod couldn't be turned off (see the message), so nothing was removed.
echo Close Buzz! Quiz World if it is running and try again.
goto :end
:inuse_studio
echo Can't restore BuzzQuestionStudio.exe: close Question Studio and run this again.
goto :end
:inuse_mm
echo Can't remove BuzzModManager.exe: close the Mod Manager and run this again.
:end
echo.
pause
endlocal
