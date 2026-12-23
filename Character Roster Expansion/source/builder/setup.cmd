@echo off
rem setup.cmd <folder>: puts the Python the builder needs in <folder>, from python.org and pypi.org, checked by SHA-256.
rem Nothing is installed in Windows. Prints one JSON object per line for Question Studio.
setlocal EnableExtensions DisableDelayedExpansion
set "OUT=%~1"
set "SYS=%SystemRoot%\System32"
set "PATH=%SYS%;%PATH%"
if exist "%OUT%\ready.txt" exit /b 0
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%\site" || goto disk
call :get 1 "Python" python.zip 4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3 https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip . || exit /b 1
call :get 2 "numpy" numpy.zip 919eb420662b0b4ba34889df503f3d5329775b0c1d5f7e5f5af4fba8315b1e30 https://files.pythonhosted.org/packages/d1/71/b1ce51834c21020d189332979d38ba7350eb6cd7ca8c8ec424a663b0ca6f/numpy-2.5.5-cp312-cp312-win_amd64.whl site || exit /b 1
call :get 3 "scipy" scipy.zip 5e4d44984abc0020154ea81b247adeddcc3ac5527b975ff798bd1ba0adc513c2 https://files.pythonhosted.org/packages/39/e7/979fd14e75008623df31ba70d6bb144700f68feadcea042021c06a05bf82/scipy-1.18.1-cp312-cp312-win_amd64.whl site || exit /b 1
call :get 5 "Pillow" pillow.zip ff3fe9eb621fbb9db4c4be33ab946f6bac5f98ab50ca8d3260503653656c961b https://files.pythonhosted.org/packages/ff/cd/73a79ecdc822076002eb24b5e1e4a530b0bb5310fcb6d239abbec877110b/pillow-13.0.0-cp312-cp312-win_amd64.whl site || exit /b 1
(echo python312.zip& echo .& echo site)> "%OUT%\python312._pth"
"%OUT%\python.exe" -c "import numpy, scipy.spatial, scipy.ndimage, scipy.interpolate, PIL.Image" >nul 2>nul || goto broken
echo ok> "%OUT%\ready.txt"
exit /b 0

:get
echo {"progress": %1, "text": "Downloading what the builder needs, only the first time: %~2..."}
curl.exe -sSfL --retry 3 -o "%OUT%\%3" "%5" 2>nul || goto net
set "HASH="
for /f "skip=1 delims=" %%H in ('certutil.exe -hashfile "%OUT%\%3" SHA256') do if not defined HASH set "HASH=%%H"
set "HASH=%HASH: =%"
if /i not "%HASH%"=="%4" goto hash
tar.exe -xf "%OUT%\%3" -C "%OUT%\%6" || goto disk
del "%OUT%\%3"
exit /b 0

:net
echo {"error": "Could not download what the builder needs. Check the internet connection and try again."}
exit /b 1
:hash
echo {"error": "A downloaded file is damaged or not the expected one. Try again later."}
exit /b 1
:disk
echo {"error": "Could not write the builder's files. Is the disk full?"}
exit /b 1
:broken
echo {"error": "The downloaded Python does not start on this PC. The builder needs 64-bit Windows 10 or 11."}
exit /b 1
