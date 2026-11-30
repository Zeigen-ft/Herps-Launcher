@echo off
setlocal
set "host_dir=%LOCALAPPDATA%\Herspers Minecraft\servers\tailscale"
if not exist "%host_dir%\server.properties" (
    echo Could not find server.properties in "%host_dir%".
    echo See OPTIMIZED-SERVER.txt if your server uses another folder.
    pause
    exit /b 2
)
call "%~dp0Host-Tailscale.cmd" --server-dir "%host_dir%"
exit /b %ERRORLEVEL%
