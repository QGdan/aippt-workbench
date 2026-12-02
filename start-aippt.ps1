param([int]$Port=8080,[string]$Project='')
$ErrorActionPreference='Stop'
if (-not $Project) { $Project=Join-Path $PSScriptRoot 'examples/workbench' }
& (Join-Path $PSScriptRoot 'app/pptflow.ps1') serve --project $Project --port $Port
exit $LASTEXITCODE
