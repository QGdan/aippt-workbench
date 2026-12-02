param([Parameter(Mandatory=$true)][string]$Plan)
$ErrorActionPreference='Stop'
$cfg=Get-Content -LiteralPath $Plan -Raw -Encoding utf8|ConvertFrom-Json
$report=@{status='running';renderer='Microsoft PowerPoint COM';sourceSha256=(Get-FileHash -LiteralPath $cfg.pptx -Algorithm SHA256).Hash;objects=@();edits=@{}}
$app=$null;$p=$null;$owned=$false
function Release-Com($obj){if($null -ne $obj){[void][Runtime.InteropServices.Marshal]::ReleaseComObject($obj)}}
function Named($shapes,[string]$name){
 return $shapes.Item([string]$name)
}
try {
 if(@(Get-Process POWERPNT -ErrorAction SilentlyContinue).Count){throw 'Existing user PowerPoint session present; left untouched.'}
 $app=New-Object -ComObject PowerPoint.Application;$owned=($app.Presentations.Count -eq 0)
 if(-not $owned){throw 'PowerPoint session is not isolated.'}
 $report.officeProcessId=@(Get-Process POWERPNT -ErrorAction Stop)[0].Id
 $report.version=$app.Version;$report.build=$app.Build
 $p=$app.Presentations.Open($cfg.pptx,$true,$false,$false)
 if($p.Slides.Count -ne 1){throw 'SVG module must contain exactly one slide'}
 $s=$p.Slides.Item(1)
 $report.slideSize=@([double]$p.PageSetup.SlideWidth,[double]$p.PageSetup.SlideHeight)
 foreach($expected in $cfg.expected){
  $shape=Named $s.Shapes $expected.name
  $row=@{name=$shape.Name;shapeId=$shape.Id;type=$shape.Type;bounds=@([double]$shape.Left,[double]$shape.Top,[double]$shape.Width,[double]$shape.Height);rotation=[double]$shape.Rotation}
  if($shape.Id -ne $expected.shapeId){throw "Shape ID changed: $($expected.name)"}
  if($expected.kind -eq 'text'){
   $row.text=[string]$shape.TextFrame.TextRange.Text
   if($row.text -cne $expected.text){throw "Native text mismatch: $($expected.name)"}
   $row.fontName=[string]$shape.TextFrame.TextRange.Font.NameFarEast
  }
  if($expected.kind -eq 'path' -and $shape.Type -ne 5){throw "Expected editable freeform: $($expected.name)"}
  if($expected.kind -eq 'image' -and $shape.Type -ne 13){throw "Expected independent picture: $($expected.name)"}
  $report.objects+=,$row;Release-Com $shape
 }
 $s.Export((Join-Path $cfg.output 'module.png'),'PNG',1280,720)
 $p.SaveCopyAs((Join-Path $cfg.output 'module.pdf'),32)
 if($cfg.editProbe){$copy=Join-Path $cfg.output 'edited.pptx';$p.SaveCopyAs($copy,24)}
 Release-Com $s;$p.Close();Release-Com $p;$p=$null
 if($cfg.editProbe){
  $p=$app.Presentations.Open($copy,$false,$false,$false);$s=$p.Slides.Item(1)
  if($cfg.targets.text){$t=Named $s.Shapes $cfg.targets.text;$report.edits.text=@{name=$t.Name;before=[string]$t.TextFrame.TextRange.Text};$t.TextFrame.TextRange.Text='WF05 文字修改已保存';Release-Com $t}
  if($cfg.targets.path){
   $t=Named $s.Shapes $cfg.targets.path;$pts=$t.Nodes.Item(1).Points
   $x=[double]$pts.GetValue(1,1)+.75;$y=[double]$pts.GetValue(1,2)+.75
   $t.Nodes.SetPosition(1,$x,$y);$t.Fill.Solid();$t.Fill.ForeColor.RGB=0xCC8822
   $report.edits.path=@{name=$t.Name;x=$x;y=$y;color=0xCC8822};Release-Com $t
  }
  if($cfg.targets.image){$t=Named $s.Shapes $cfg.targets.image;$t.Left+=4;$report.edits.image=@{name=$t.Name;left=[double]$t.Left};Release-Com $t}
  Release-Com $s;$p.Save();$p.Close();Release-Com $p;$p=$null
  $p=$app.Presentations.Open($copy,$true,$false,$false);$s=$p.Slides.Item(1)
  if($report.edits.text){$t=Named $s.Shapes $report.edits.text.name;$report.edits.text.passed=([string]$t.TextFrame.TextRange.Text -ceq 'WF05 文字修改已保存');Release-Com $t;if(-not $report.edits.text.passed){throw 'Text edit did not persist'}}
  if($report.edits.path){
   $t=Named $s.Shapes $report.edits.path.name;$pts=$t.Nodes.Item(1).Points
   $report.edits.path.passed=([Math]::Abs([double]$pts.GetValue(1,1)-$report.edits.path.x) -lt .1 -and [Math]::Abs([double]$pts.GetValue(1,2)-$report.edits.path.y) -lt .1 -and [int]$t.Fill.ForeColor.RGB -eq $report.edits.path.color)
   Release-Com $t;if(-not $report.edits.path.passed){throw 'Freeform node/color edit did not persist'}
  }
  if($report.edits.image){$t=Named $s.Shapes $report.edits.image.name;$report.edits.image.passed=([Math]::Abs([double]$t.Left-$report.edits.image.left) -lt .1);Release-Com $t;if(-not $report.edits.image.passed){throw 'Picture move did not persist'}}
  $s.Export((Join-Path $cfg.output 'edited.png'),'PNG',1280,720)
  Release-Com $s;$p.Close();Release-Com $p;$p=$null
 }
 $report.sourceUnchanged=((Get-FileHash -LiteralPath $cfg.pptx -Algorithm SHA256).Hash -eq $report.sourceSha256)
 if(-not $report.sourceUnchanged){throw 'Source module changed'}
 $report.status='passed'
}catch{$report.status='failed';$report.error=$_.Exception.Message;$report.errorLocation=$_.ScriptStackTrace}
finally {
 if($null -ne $p){try{$p.Close()}catch{};Release-Com $p}
 if($null -ne $app){if($owned){try{if($app.Presentations.Count -eq 0){$app.Quit()}}catch{}};Release-Com $app}
 [GC]::Collect();[GC]::WaitForPendingFinalizers()
 $report.finishedAt=[DateTimeOffset]::Now.ToString('o')
 $report|ConvertTo-Json -Depth 12|Set-Content -LiteralPath (Join-Path $cfg.output 'office-result.json') -Encoding utf8
}
if($report.status -ne 'passed'){Write-Error $report.error;exit 2}
Write-Output 'PowerPoint render, native object readback and requested edits passed.'
