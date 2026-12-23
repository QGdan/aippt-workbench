param(
    [Parameter(Mandatory=$true)][string]$InputPptx,
    [Parameter(Mandatory=$true)][string]$OutputPng,
    [Parameter(Mandatory=$true)][int]$Page,
    [Parameter(Mandatory=$true)][int]$Width
)
$ErrorActionPreference='Stop'
$source=(Resolve-Path -LiteralPath $InputPptx).Path
if ($Page -lt 1 -or $Width -lt 1 -or [IO.Path]::GetExtension($OutputPng) -ne '.png' -or (Test-Path -LiteralPath $OutputPng)) {throw 'Choose one page and an unused PNG destination.'}
if (Get-Process -Name POWERPNT -ErrorAction SilentlyContinue) {throw '已有 PowerPoint 窗口，未触碰现有会话。'}
$app=$deck=$slide=$null
$owned=$false
try {
    $app=New-Object -ComObject PowerPoint.Application
    $owned=($app.Presentations.Count -eq 0)
    if (!$owned) {throw '现有演示文稿已保留。'}
    $app.AutomationSecurity=3
    $deck=$app.Presentations.Open($source,-1,0,0)
    $height=[int][Math]::Round($Width*$deck.PageSetup.SlideHeight/$deck.PageSetup.SlideWidth)
    $slide=$deck.Slides.Item($Page)
    $slide.Export($OutputPng,'PNG',$Width,$height)
    if (!(Test-Path -LiteralPath $OutputPng -PathType Leaf)) {throw '单页导出失败'}
    [ordered]@{renderer='PowerPoint';version=[string]$app.Version;build=[string]$app.Build;page=$Page;slideId=[int]$slide.SlideID;width=$Width;height=$height} | ConvertTo-Json -Compress
} finally {
    if ($slide) {[void][Runtime.InteropServices.Marshal]::ReleaseComObject($slide)}
    if ($deck) {$deck.Close();[void][Runtime.InteropServices.Marshal]::ReleaseComObject($deck)}
    if ($app) {
        if ($owned -and $app.Presentations.Count -eq 0) {$app.Quit()}
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
    }
}
