@echo off
setlocal
echo Close Herps, the game and server before continuing.
set "ROOT=%LOCALAPPDATA%\Programs\Herps 4"
if exist "%~dp0Herps Launcher.exe" set "ROOT=%~dp0."
echo Target folder is "%ROOT%"
choice /M "Continue with Install"
if errorlevel 2 exit /b
"%ROOT%\runtime\python.exe" -I -B "%~dp0update.py" "%ROOT%" "install"
pause
