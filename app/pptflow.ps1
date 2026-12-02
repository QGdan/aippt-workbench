param([Parameter(ValueFromRemainingArguments=$true)][string[]]$CommandArgs)
$ErrorActionPreference='Stop'
$previous=$env:PYTHONPATH
$env:PYTHONPATH=Join-Path $PSScriptRoot 'src'
try {
 & python -X utf8 -m pptflow @CommandArgs
 $result=$LASTEXITCODE
} finally {
 $env:PYTHONPATH=$previous
}
exit $result
