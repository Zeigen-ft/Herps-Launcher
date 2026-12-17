@echo off
setlocal
set "work=%LOCALAPPDATA%\H21-vcb41bda\work"
if not "%~1"=="" set "work=%~1"
set "engine=D:\HERPS KIT"
if not "%~2"=="" set "engine=%~2"
if not exist "%work%\venv\Scripts\python.exe" (
 echo Could not find your R21 kit. See README.txt.
 pause
 exit /b 1
)
"%work%\venv\Scripts\python.exe" -I -X utf8 "%~dp0setup22.py" "%work%" "%engine%"
set "result=%ERRORLEVEL%"
pause
exit /b %result%
