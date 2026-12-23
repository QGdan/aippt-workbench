param(
    [Parameter(Mandatory=$true,ParameterSetName='Single')][string]$InputPptx,
    [Parameter(Mandatory=$true,ParameterSetName='Single')][string]$OutputFolder,
    [Parameter(Mandatory=$true,ParameterSetName='Batch')][string]$BatchFile,
    [Parameter(Mandatory=$true)][int]$Width,
    [int]$Page=0
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
function Export-OverviewPages([string]$SourceFile,[string]$OutputFolder) {
    $source=(Resolve-Path -LiteralPath $SourceFile).Path
    if ($Page -lt 0 -or $Width -lt 1 -or !(Test-Path -LiteralPath $OutputFolder -PathType Container)) {throw '无效的导图参数。'}
    $deck=$slide=$null
    try {
        $repaired=$false
        try { $deck=$app.Presentations.Open($source,-1,0,0) }
        catch {
            if ([IO.Path]::GetExtension($source) -ne '.pptx' -or $app.Presentations.Count -ne 0) {throw}
            # Only use the Office repair view when the original page identities survive intact.
            $zip=[IO.Compression.ZipFile]::OpenRead($source)
            try {
                $part=$zip.GetEntry('ppt/presentation.xml')
                if (!$part -or $part.Length -gt 16777216) {throw '无法检查原始页序'}
                $stream=$part.Open()
                try {
                    $xml=[xml]::new()
                    $xml.XmlResolver=$null
                    $xml.Load($stream)
                    $ids=@($xml.SelectNodes("/*[local-name()='presentation']/*[local-name()='sldIdLst']/*[local-name()='sldId']") | ForEach-Object { [int]$_.GetAttribute('id') })
                } finally { $stream.Dispose() }
            } finally { $zip.Dispose() }
            $deck=$app.Presentations.Open2007($source,-1,0,0,-1)
            if (!$ids.Count -or $deck.Slides.Count -ne $ids.Count) {throw '修复视图丢页，未导出'}
            for ($pos=0; $pos -lt $ids.Count; $pos++) {
                if ([int]$deck.Slides.Item($pos+1).SlideId -ne $ids[$pos]) {throw '修复视图页序改变，未导出'}
            }
            $repaired=$true
        }
        $height=[int][Math]::Round($Width*$deck.PageSetup.SlideHeight/$deck.PageSetup.SlideWidth)
        $count=[int]$deck.Slides.Count
        if ($count -lt 1 -or $Page -gt $count) {throw "没有指定页，原件共 $count 页。"}
        $first=if($Page){$Page}else{1}
        $last=if($Page){$Page}else{$count}
        for ($n=$first; $n -le $last; $n++) {
            $slide=$deck.Slides.Item($n)
            $target=Join-Path $OutputFolder ('page-{0:D4}.jpg' -f $n)
            if (Test-Path -LiteralPath $target) {throw '导出目录已有同名文件。'}
            $slide.Export($target,'JPG',$Width,$height)
            if (!(Test-Path -LiteralPath $target -PathType Leaf)) {throw "第 $n 页未导出。"}
            [ordered]@{page=$n;repairView=$repaired;slideId=[int]$slide.SlideID;width=$Width;height=$height;slideCount=$count;version=[string]$app.Version;build=[string]$app.Build}
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($slide)
            $slide=$null
        }
    } finally {
        if ($slide) {[void][Runtime.InteropServices.Marshal]::ReleaseComObject($slide)}
        if ($deck) {$deck.Close();[void][Runtime.InteropServices.Marshal]::ReleaseComObject($deck)}
    }
}
if (Get-Process -Name POWERPNT -ErrorAction SilentlyContinue) {throw 'OFFICE_BUSY'}
$app=$null
$owned=$false
try {
    $app=New-Object -ComObject PowerPoint.Application
    $owned=($app.Presentations.Count -eq 0)
    if (!$owned) {throw 'OFFICE_BUSY'}
    $originalSecurity=$app.AutomationSecurity
    $originalAlerts=$app.DisplayAlerts
    $app.AutomationSecurity=3
    $app.DisplayAlerts=1
    if ($BatchFile) {
        $jobs=Get-Content -LiteralPath $BatchFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($job in $jobs) {
            if ($app.Presentations.Count -ne 0) {throw 'OFFICE_BUSY'}
            try {
                $pages=@(Export-OverviewPages $job.source $job.output)
                $result=@{key=$job.key;pages=$pages}
            } catch {
                $result=@{key=$job.key;error=$_.Exception.Message}
            }
            $result | ConvertTo-Json -Depth 5 -Compress
        }
    } else {
        Export-OverviewPages $InputPptx $OutputFolder | ForEach-Object { $_ | ConvertTo-Json -Compress }
    }
} finally {
    if ($app) {
        if ($owned) {
            if ($app.Presentations.Count -eq 0) {$app.Quit()}
            else {$app.AutomationSecurity=$originalSecurity;$app.DisplayAlerts=$originalAlerts}
        }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
    }
}
