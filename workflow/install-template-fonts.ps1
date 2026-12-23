param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$fontRoot = (Resolve-Path (Join-Path $repoRoot '.aippt/template-packs/fonts')).Path
$manifestPath = Join-Path $fontRoot 'font-manifest.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$localFontRoot = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Microsoft/Windows/Fonts'
$registryPath = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
if (-not (Test-Path $registryPath)) { New-Item -Path $registryPath -Force | Out-Null }
$changed = @()
$createdFiles = @()
$createdRegistry = @()
try {
  foreach ($asset in $manifest.assets) {
    $source = Join-Path $fontRoot $asset.localFile
    $expectedHash = $asset.sha256.ToLowerInvariant()
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Missing staged font: $($asset.id)" }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) { throw "Staged font hash mismatch: $($asset.id)" }
    $extension = [IO.Path]::GetExtension($asset.localFile).ToLowerInvariant()
    $kind = if ($extension -eq '.otf') { 'OpenType' } else { 'TrueType' }
    $installedName = "ppt-template-$($asset.id)$extension"
    $target = Join-Path $localFontRoot $installedName
    $family = @($asset.fontNames.'1')[0]
    $valueName = "$family ($kind)"
    if ($Uninstall) {
      $regNow = Get-ItemProperty -LiteralPath $registryPath
      $value = $regNow.PSObject.Properties[$valueName]
      if ($value -and [string]$value.Value -eq $installedName) {
        if (Test-Path -LiteralPath $target -PathType Leaf) {
          if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) { throw "Installed font changed; kept file: $installedName" }
          Remove-Item -LiteralPath $target -Force
        }
        Remove-ItemProperty -LiteralPath $registryPath -Name $valueName
        $changed += $asset.id
      }
      continue
    }
    if (-not (Test-Path -LiteralPath $localFontRoot)) { New-Item -ItemType Directory -Path $localFontRoot -Force | Out-Null }
    if (Test-Path -LiteralPath $target -PathType Leaf) {
      if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) { throw "A different font already exists at $installedName" }
    } else {
      Copy-Item -LiteralPath $source -Destination $target
      $createdFiles += $asset.id
      $changed += $asset.id
    }
    $regNow = Get-ItemProperty -LiteralPath $registryPath
    $value = $regNow.PSObject.Properties[$valueName]
    if ($value -and [string]$value.Value -ne $installedName) { throw "A different font registration already exists for $($asset.id)" }
    if (-not $value) { New-ItemProperty -LiteralPath $registryPath -Name $valueName -Value $installedName -PropertyType String -Force | Out-Null; $createdRegistry += $asset.id }
    $asset | Add-Member -NotePropertyName installedFile -NotePropertyValue $installedName -Force
    $asset | Add-Member -NotePropertyName registryValue -NotePropertyValue $valueName -Force
  }
  if ($Uninstall) {
    $manifest.installation = [pscustomobject]@{ status='uninstalled'; scope='current-user'; removed=$changed }
    $manifest.notInstalled = $true
    foreach ($asset in $manifest.assets) { $asset.PSObject.Properties.Remove('installedFile'); $asset.PSObject.Properties.Remove('registryValue') }
  } else {
    $manifest.installation = [pscustomobject]@{ status='installed'; scope='current-user'; directory=$localFontRoot; entries=$manifest.assets.Count }
    $manifest.notInstalled = $false
  }
  $manifest | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
  Add-Type -AssemblyName System.Drawing
  Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public static class SessionFontResource { [DllImport("gdi32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern int AddFontResourceW(string fileName); [DllImport("gdi32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool RemoveFontResourceW(string fileName); }' -ErrorAction SilentlyContinue
  if (-not $Uninstall) {
    foreach ($asset in $manifest.assets) {
      $extension = [IO.Path]::GetExtension($asset.localFile).ToLowerInvariant()
      $installedName = "ppt-template-$($asset.id)$extension"
      $target = Join-Path $localFontRoot $installedName
      $added = [SessionFontResource]::AddFontResourceW($target)
      if ($added -lt 1) { throw "Could not load font into current Windows session: $($asset.id)" }
    }
  } else {
    foreach ($asset in $manifest.assets) {
      $extension = [IO.Path]::GetExtension($asset.localFile).ToLowerInvariant()
      $installedName = "ppt-template-$($asset.id)$extension"
      $target = Join-Path $localFontRoot $installedName
      if (Test-Path -LiteralPath $target -PathType Leaf) { [void][SessionFontResource]::RemoveFontResourceW($target) }
    }
  }
  Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class FontChangeBroadcast { [DllImport("user32.dll", SetLastError=true)] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam, uint flags, uint timeout, out IntPtr result); }' -ErrorAction SilentlyContinue
  $result = [IntPtr]::Zero
  [void][FontChangeBroadcast]::SendMessageTimeout([IntPtr]0xffff, 0x001D, [IntPtr]::Zero, [IntPtr]::Zero, 0x0002, 2000, [ref]$result)
  [pscustomobject]@{ status=if ($Uninstall) {'uninstalled'} else {'installed'}; scope='current-user'; changed=$changed.Count; total=$manifest.assets.Count } | ConvertTo-Json -Compress
} catch {
  if (-not $Uninstall) {
    foreach ($asset in $manifest.assets) {
      $extension = [IO.Path]::GetExtension($asset.localFile).ToLowerInvariant()
      $installedName = "ppt-template-$($asset.id)$extension"
      $target = Join-Path $localFontRoot $installedName
      $kind = if ($extension -eq '.otf') { 'OpenType' } else { 'TrueType' }
      $family = @($asset.fontNames.'1')[0]
      $valueName = "$family ($kind)"
      if ($createdRegistry -contains $asset.id) { Remove-ItemProperty -LiteralPath $registryPath -Name $valueName -ErrorAction SilentlyContinue }
      if (($createdFiles -contains $asset.id) -and (Test-Path -LiteralPath $target -PathType Leaf)) {
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -eq $asset.sha256.ToLowerInvariant()) { Remove-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue }
      }
    }
  }
  throw
}
