@echo off
setlocal
if not exist "%~dp0armor.pyz" (
  echo Extract the entire ZIP before starting setup.
  pause
  exit /b 1
)
py -3.12 -I "%~dp0armor.pyz" %*
set "result=%ERRORLEVEL%"
if not "%result%"=="0" echo Setup failed. Python 3.12 and the original JAR are required.
pause
exit /b %result%
