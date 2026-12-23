$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
  & python -m pip install -e './app[svg,ingest,gallery]'
  if ($LASTEXITCODE -ne 0) { throw 'Python 依赖安装失败' }
  & npm --prefix app ci
  if ($LASTEXITCODE -ne 0) { throw 'Node 依赖安装失败' }
  Write-Output '安装完成。运行 .\start-aippt.ps1，然后在网页设置中配置模型。'
} finally { Pop-Location }
