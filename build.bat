@echo off
rem Builds RhythmChartStudio.exe into the dist folder. Needs Python 3.10+ (3.14 works).
cd /d "%~dp0"
python -m pip install --upgrade pip || goto fail
rem pygame and pygame-ce can't be installed together
python -m pip uninstall -y pygame >nul 2>&1
python -m pip install --only-binary=:all: -r requirements.txt pyinstaller || goto fail
if exist "dist\RhythmChartStudio.exe" (
  del "dist\RhythmChartStudio.exe" >nul 2>&1
  if exist "dist\RhythmChartStudio.exe" (
    echo.
    echo RhythmChartStudio.exe is still open. Close it, then run build.bat again.
    goto fail
  )
)
rem bundle\ (made by build_bundled.bat) is packed into the exe when it's there
set EXTRA=
if exist "bundle\sprites" set EXTRA=--add-data "bundle;bundle"
set ICON=%~dp0icon.ico
if exist "bundle\icon.ico" set ICON=%~dp0bundle\icon.ico
if exist "%ICON%" set EXTRA=%EXTRA% --icon "%ICON%"
if not exist "%ICON%" echo WARNING: no icon.ico, the exe gets the default icon
python -m PyInstaller --noconfirm --onefile --windowed --name RhythmChartStudio %EXTRA% --add-data "fonts;fonts" --add-data "rcs\gamecode;rcs\gamecode" main.py || goto fail
python tools\check_icon.py "dist\RhythmChartStudio.exe" "%ICON%"
rem Explorer caches exe icons
ie4uinit.exe -ClearIconCache >nul 2>&1
ie4uinit.exe -show >nul 2>&1
echo.
echo Done. Your exe is in dist\RhythmChartStudio.exe
pause
exit /b 0
:fail
echo.
echo BUILD FAILED - scroll up for the first error.
pause
exit /b 1
