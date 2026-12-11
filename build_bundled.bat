@echo off
rem Rebuilds bundle\ from your exported game files, then builds the exe with them inside.
rem Usage: build_bundled.bat [CODE_DIR SPRITES_DIR [SFX_DIR]]   (asks for anything missing)
cd /d "%~dp0"
python -m pip install --only-binary=:all: -r requirements.txt || goto fail
python tools\make_bundle.py %* || goto fail
call build.bat
exit /b %errorlevel%
:fail
echo.
echo BUILD FAILED - scroll up for the first error.
pause
exit /b 1
