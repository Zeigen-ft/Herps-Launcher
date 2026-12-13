@echo off
setlocal DisableDelayedExpansion
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
set "HERPS_PACKAGE_DIR=%~dp0"
set "HERPS_REPORT=%~1"
powershell.exe -NoLogo -NoProfile -Command ^
 "$ErrorActionPreference='Stop';" ^
 "$zip=Join-Path $env:HERPS_PACKAGE_DIR 'Herspers-Minecraft-Windows-x64.zip';" ^
 "if (!(Test-Path -LiteralPath $zip -PathType Leaf)) { throw 'Place this starter next to the original GitHub download Herspers-Minecraft-Windows-x64.zip.' };" ^
 "if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne '89e88128f61dc15f454ef1daa7ace79c66a2448b55e41d813d6c122ffc1dce04') { throw 'Wrong or incomplete ZIP. Download the original artifact from run 48996092150.' };" ^
 "if (!$env:HERPS_REPORT) { Add-Type -AssemblyName System.Windows.Forms; $dialog=New-Object System.Windows.Forms.OpenFileDialog; $dialog.Title='Choose the performance report in your existing server reports folder'; $dialog.Filter='Performance reports|perf-*.txt;perf-*.json'; if ($dialog.ShowDialog() -ne 'OK') { exit 1 }; $env:HERPS_REPORT=$dialog.FileName };" ^
 "$report=Get-Item -LiteralPath $env:HERPS_REPORT;" ^
 "if ($report.PSIsContainer -or $report.Directory.Name -ne 'reports' -or $report.Name -notmatch '^perf-.+[.](txt|json)$') { throw 'Select an original perf report inside the server reports folder.' };" ^
 "$server=$report.Directory.Parent.FullName;" ^
 "$properties=Get-Content -LiteralPath (Join-Path $server 'server.properties');" ^
 "function Read-Property($key) { $lines=@($properties | Where-Object { $_ -cmatch ('^'+$key+'=') }); if ($lines.Count -ne 1) { throw ('Missing or ambiguous '+$key) }; return $lines[0].Substring($key.Length+1) };" ^
 "$level=Read-Property 'level-name'; $port=Read-Property 'server-port';" ^
 "if ($level -notmatch '^[a-z0-9_ -][a-z0-9_. -]*$' -or $level.Trim() -ne $level -or $level.EndsWith('.') -or $port -notmatch '^[0-9]{1,5}$' -or [int]$port -lt 1 -or [int]$port -gt 65535) { throw 'Check level-name and server-port. No changes made.' };" ^
 "$save=Get-Item -LiteralPath (Join-Path (Join-Path $server $level) 'level.dat');" ^
 "if ($save.PSIsContainer -or !$save.Length -or !(Test-Path -LiteralPath (Join-Path $server 'eula.txt') -PathType Leaf)) { throw 'Existing save or EULA file missing.' };" ^
 "Write-Host 'Existing world:' $save.FullName; Write-Host 'Last saved:' $save.LastWriteTime 'Port:' $port;" ^
 "if ($env:HERPS_CHECK_ONLY -ne '1' -and (Read-Host 'Check the world path and date. After stopping and backing up the old host, type START to host this world') -cne 'START') { exit 1 };" ^
 "$base=Join-Path $env:LOCALAPPDATA 'HerpsHost-c67130b'; $bundle=Join-Path $base 'Herspers-Minecraft';" ^
 "if (!(Test-Path -LiteralPath $base)) { New-Item -ItemType Directory -Path $base | Out-Null; Expand-Archive -LiteralPath $zip -DestinationPath $base; Expand-Archive -LiteralPath (Join-Path $base 'herspers-minecraft-windows-x86_64.zip') -DestinationPath $base };" ^
 "$meta=Get-Content -Raw -LiteralPath (Join-Path $bundle 'build-metadata.json') | ConvertFrom-Json;" ^
 "if ($meta.stage_only -ne $false -or $meta.engine_source.patches_sha256 -ne 'c360bd885df6c7876be64488df9a04f756c06b970383c81b5d6a39706279accc') { throw 'Unexpected host version.' };" ^
 "foreach ($name in 'Herspers-Minecraft.exe','horizon-client.exe','horizon-prepare.exe') { $dir=if ($name -eq 'Herspers-Minecraft.exe') { $bundle } else { Join-Path $bundle 'bin' }; if ((Get-FileHash -LiteralPath (Join-Path $dir $name) -Algorithm SHA256).Hash -ne $meta.binaries.$name.sha256) { throw ('Check failed for '+$name) } };" ^
 "if (!(Test-Path -LiteralPath $save.FullName -PathType Leaf)) { throw 'Save no longer present.' };" ^
 "if ($env:HERPS_CHECK_ONLY -eq '1') { Write-Host 'Host check passed'; exit 0 };" ^
 "& (Join-Path $bundle 'Herspers-Minecraft.exe') --host-tailscale --server-dir $server --port $port; exit $LASTEXITCODE"
set "result=%ERRORLEVEL%"
if not "%result%"=="0" if not "%HERPS_CHECK_ONLY%"=="1" pause
exit /b %result%
