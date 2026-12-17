$ErrorActionPreference = 'Stop'
$entry = Join-Path $PSScriptRoot 'profile.py'
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 $entry @args
} elseif (Get-Command python3 -ErrorAction SilentlyContinue) {
    & python3 $entry @args
} else {
    & python $entry @args
}
exit $LASTEXITCODE
