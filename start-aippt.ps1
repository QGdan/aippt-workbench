param([int]$Port=8080,[string]$Project='')
$ErrorActionPreference='Stop'
if (-not $Project) { $Project=Join-Path $PSScriptRoot 'examples/workbench' }
$serveArgs=@('serve','--project',$Project,'--port',"$Port")
if (-not (Test-Path -LiteralPath (Join-Path $Project 'project.json'))) { $serveArgs+='--new' }
& (Join-Path $PSScriptRoot 'app/pptflow.ps1') @serveArgs
exit $LASTEXITCODE
