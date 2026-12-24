param(
 [Parameter(Mandatory=$true)][string]$InputPptx,
 [Parameter(Mandatory=$true)][string]$OutputDir,
 [Parameter(Mandatory=$true)][string]$PlanFile,
 [string]$MapFile,
 [switch]$MeasureGroups
)
$ErrorActionPreference='Stop'
$report=@{status='failed';renderer='Microsoft PowerPoint COM';started=[DateTimeOffset]::Now.ToString('o');textBounds=@();svgObjects=@();edits=@();artifacts=@()}
$app=$null;$pres=$null;$owned=$false;$created=$false;$excelSession=$null;$ownedProcessId=$null;$quittingOwned=$false
function Release-Com($value){if($null -ne $value){[Runtime.InteropServices.Marshal]::ReleaseComObject($value)|Out-Null}}
function Shape-ById($shapes,[int]$id,[bool]$recursive=$false){
 for($i=1;$i -le $shapes.Count;$i++){
  $shape=$shapes.Item($i)
  if([int]$shape.Id -eq $id){return $shape}
  if($recursive -and $shape.Type -eq 6){
   $found=Shape-ById $shape.GroupItems $id $true
   if($null -ne $found){Release-Com $shape;return $found}
  }
  Release-Com $shape
 }
 return $null
}
function Edit-Target($op){
 if($op.path){
  $ids=@($op.path);$shape=Shape-ById $pres.Slides.Item([int]$op.slide).Shapes ([int]$ids[0])
  if($null -eq $shape){throw ('Mapped root shape ID not found: '+$ids[0])}
  if($ids.Count -gt 1){
   # PowerPoint flattens some nested groups in GroupItems. Slide shape IDs remain
   # unique, so resolve the leaf within the mapped root rather than each XML group.
   $parent=$shape;$shape=Shape-ById $parent.GroupItems ([int]$ids[-1]) $true;Release-Com $parent
   if($null -eq $shape){throw ('Mapped descendant shape ID not found: '+$ids[-1])}
  }
  return $shape
 }
 $shape=$pres.Slides.Item([int]$op.slide).Shapes.Item([string]$op.name)
 if($op.targetName){$child=$shape.GroupItems.Item([string]$op.targetName);Release-Com $shape;return $child}
 return $shape
}
function Group-Anchor($shape,$op){
 if($op.anchorId){
  $anchor=Shape-ById $shape.GroupItems ([int]$op.anchorId) $true
  if($null -eq $anchor){throw ('Mapped group anchor ID not found: '+$op.anchorId)}
  return $anchor
 }
 return $shape.GroupItems.Item([string]$op.anchorName)
}
function Measure-Text($shape,[int]$page,[string]$name,[bool]$cell=$false,[int[]]$parents=@()){
 if($MeasureGroups -and $shape.Type -eq 6){
  for($k=1;$k -le $shape.GroupItems.Count;$k++){
   $child=$shape.GroupItems.Item($k)
   try { Measure-Text $child $page ($name+'/'+$child.Name) $false ($parents+@([int]$shape.Id)) }
   finally { Release-Com $child }
  }
  return
 }
 if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1){
  $range=$shape.TextFrame.TextRange
  $row=@{slide=$page;name=$name;wordWrap=[int]$shape.TextFrame.WordWrap;coordinateSpace=$(if($cell){'cell-local-size-only'}else{'slide'});text=[string]$range.Text;fontSize=[double]$range.Font.Size;
   frame=@([double]$shape.Left,[double]$shape.Top,[double]$shape.Width,[double]$shape.Height);
   bound=@([double]$range.BoundLeft,[double]$range.BoundTop,[double]$range.BoundWidth,[double]$range.BoundHeight);
   margins=@([double]$shape.TextFrame.MarginLeft,[double]$shape.TextFrame.MarginTop,[double]$shape.TextFrame.MarginRight,[double]$shape.TextFrame.MarginBottom);
   lineCount=[int]$range.Lines().Count}
  if($MeasureGroups){
   $row.shapeId=[int]$shape.Id
   $row.groupPath=$parents
   $row.fontName=[string]$range.Font.Name
   $row.eastAsianFont=[string]$range.Font.NameFarEast
  }
  $report.textBounds+=$row
  Release-Com $range
 }
}
function Export-Pages([string]$prefix){
 $width=1600;$height=[int][Math]::Round($width*$pres.PageSetup.SlideHeight/$pres.PageSetup.SlideWidth)
 for($i=1;$i -le $pres.Slides.Count;$i++){
  $slide=$pres.Slides.Item($i)
  $slide.Export((Join-Path $OutputDir ('{0}-{1:d3}.png' -f $prefix,$i)),'PNG',$width,$height)
  if($prefix -eq 'slide'){
   for($j=1;$j -le $slide.Shapes.Count;$j++){
    $shape=$slide.Shapes.Item($j)
    Measure-Text $shape $i ([string]$shape.Name)
    if($shape.HasTable -eq -1){
     for($r=1;$r -le $shape.Table.Rows.Count;$r++){for($c=1;$c -le $shape.Table.Columns.Count;$c++){
      $cellShape=$shape.Table.Cell($r,$c).Shape;Measure-Text $cellShape $i ($shape.Name+"/cell-$r-$c") $true;Release-Com $cellShape
     }}
    }
    Release-Com $shape
   }
  }
  Release-Com $slide
 }
}
try{
 if(Test-Path -LiteralPath $OutputDir){throw 'A fresh render directory is required.'}
 New-Item -ItemType Directory -Path $OutputDir -Force|Out-Null;$created=$true
 if(@(Get-Process POWERPNT -ErrorAction SilentlyContinue).Count){throw 'Existing PowerPoint session; close it before isolated rendering. No session was changed.'}
 $plan=@(Get-Content -LiteralPath $PlanFile -Raw -Encoding utf8|ConvertFrom-Json)
 if(@($plan|Where-Object kind -eq 'chart').Count -and @(Get-Process EXCEL -ErrorAction SilentlyContinue).Count){throw 'Existing Excel session; close it before the chart edit probe. No session was changed.'}
 $source=(Resolve-Path -LiteralPath $InputPptx).Path
 $report.sourceSha256=(Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
 $report.rendererScriptSha256=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
 $app=New-Object -ComObject PowerPoint.Application
 $owned=($app.Presentations.Count -eq 0)
 if(-not $owned){throw 'PowerPoint has an existing presentation; leaving it untouched.'}
 $ownedProcesses=@(Get-Process POWERPNT -ErrorAction SilentlyContinue)
 if($ownedProcesses.Count -eq 1){$ownedProcessId=$ownedProcesses[0].Id}
 $report.version=[string]$app.Version;$report.build=[string]$app.Build
 $pres=$app.Presentations.Open($source,$true,$false,$false)
 $report.slideCount=[int]$pres.Slides.Count
 if($MeasureGroups){$report.groupTextMeasured=$true}
 if($MapFile){
  $map=Get-Content -LiteralPath $MapFile -Raw -Encoding utf8|ConvertFrom-Json
  for($page=1;$page -le $map.slides.Count;$page++){
   foreach($prop in $map.slides[$page-1].elements.PSObject.Properties){
    $entry=$prop.Value;if($entry.type -ne 'svg'){continue}
    $group=$pres.Slides.Item($page).Shapes.Item([string]$entry.name)
    if($group.Type -ne 6 -or $group.GroupItems.Count -ne $entry.children.Count){throw 'Module group did not survive import'}
    foreach($expected in $entry.children){
     $child=$group.GroupItems.Item([string]$expected.name)
     $row=@{slide=$page;group=$entry.name;name=$child.Name;shapeId=[int]$child.Id;type=[int]$child.Type;
       bounds=@([double]$child.Left,[double]$child.Top,[double]$child.Width,[double]$child.Height)}
     if($child.Id -ne $expected.shapeId){throw ('Module child ID differs: '+$expected.name)}
     if($expected.kind -eq 'text'){$row.text=[string]$child.TextFrame.TextRange.Text;if($row.text -cne $expected.text){throw ('Module text differs: '+$expected.name)}}
     if($expected.kind -eq 'path' -and $child.Type -ne 5){throw ('Module path is not a freeform: '+$expected.name)}
     if($expected.kind -eq 'image' -and $child.Type -ne 13){throw ('Module image is not a picture: '+$expected.name)}
     $report.svgObjects+=,$row;Release-Com $child
    }
    Release-Com $group
   }
  }
 }
 Export-Pages 'slide'
 $pres.SaveCopyAs((Join-Path $OutputDir 'deck.pdf'),32)
 if($plan.Count){
  $copy=Join-Path $OutputDir 'edited.pptx'
  $pres.SaveCopyAs($copy,24);$pres.Close();Release-Com $pres;$pres=$null
  $pres=$app.Presentations.Open($copy,$false,$false,$false)
  foreach($op in $plan){
   $shape=Edit-Target $op
   $edit=@{kind=$op.kind;slide=$op.slide;name=$op.name;passed=$false}
   switch($op.kind){
    'svg-text' {$shape.TextFrame.TextRange.Text=[string]$op.value;$edit.expected=[string]$op.value}
    'svg-group' {
     $anchor=Group-Anchor $shape $op
     $edit.anchorExpected=[double]$anchor.Left+[double]$op.delta;Release-Com $anchor
     $edit.expected=[double]$shape.Left+[double]$op.delta;$shape.Left=$edit.expected
     # Child edit expectations use slide coordinates, so compose this later move.
     foreach($previous in $report.edits){
      if($previous.slide -eq $op.slide -and $previous.name -eq $op.name){
       if($previous.kind -eq 'svg-path'){$previous.x+=[double]$op.delta}
       if($previous.kind -eq 'svg-image'){$previous.expected+=[double]$op.delta}
      }
     }
    }
    'svg-image' {$edit.expected=[double]$shape.Left+[double]$op.delta;$shape.Left=$edit.expected}
    'svg-path' {
     $pts=$shape.Nodes.Item(1).Points
     $edit.x=[double]$pts.GetValue(1,1)+[double]$op.delta;$edit.y=[double]$pts.GetValue(1,2)+[double]$op.delta
     $shape.Nodes.SetPosition(1,$edit.x,$edit.y);$shape.Fill.Solid();$shape.Fill.ForeColor.RGB=[int]$op.color;$edit.color=[int]$op.color
    }
    'text' {$shape.TextFrame.TextRange.Text=[string]$op.value;$edit.expected=[string]$op.value}
    'fit-text-frame' {
     if($shape.TextFrame.WordWrap -ne 0){throw 'Frame fitting is limited to nonwrapping text.'}
     $range=$shape.TextFrame.TextRange;$edit.text=[string]$range.Text
     $right=[double]$range.BoundLeft+[double]$range.BoundWidth;$bottom=[double]$range.BoundTop+[double]$range.BoundHeight
     if($right -gt $pres.PageSetup.SlideWidth -or $bottom -gt $pres.PageSetup.SlideHeight){throw 'Text is outside the canvas; re-layout is required.'}
     $edit.before=@([double]$shape.Width,[double]$shape.Height)
     $shape.Width=[Math]::Min($pres.PageSetup.SlideWidth-$shape.Left,[Math]::Max($shape.Width,$right-$shape.Left+[double]$op.padding))
     $shape.Height=[Math]::Min($pres.PageSetup.SlideHeight-$shape.Top,[Math]::Max($shape.Height,$bottom-$shape.Top+[double]$op.padding))
     $edit.expected=@([double]$shape.Width,[double]$shape.Height);Release-Com $range
    }
    'chart-labels' {
     $chart=$shape.Chart
     for($s=1;$s -le $chart.SeriesCollection().Count;$s++){$series=$chart.SeriesCollection($s);$series.HasDataLabels=[bool]$op.show;Release-Com $series}
     $edit.expected=[bool]$op.show;Release-Com $chart
    }
    'table' {$shape.Table.Cell([int]$op.row,[int]$op.column).Shape.TextFrame.TextRange.Text=[string]$op.value;$edit.expected=[string]$op.value}
    'image' {$edit.expected=[double]$shape.Left+[double]$op.delta;$shape.Left=$edit.expected}
    'shape' {$shape.Fill.Solid();$shape.Fill.ForeColor.RGB=[int]$op.color;$edit.expected=[int]$op.color}
    'connector' {
     $target=$pres.Slides.Item([int]$op.slide).Shapes.Item([string]$op.target)
     $edit.beforeTop=[double]$target.Top;$edit.expected=$edit.beforeTop+[double]$op.delta
     $edit.beforeBox=@([double]$shape.Left,[double]$shape.Top,[double]$shape.Width,[double]$shape.Height)
     $target.Top=$edit.expected
     foreach($name in $op.related){$conn=$pres.Slides.Item([int]$op.slide).Shapes.Item([string]$name);$conn.RerouteConnections();Release-Com $conn}
     $edit.targetText=[string]$target.TextFrame.TextRange.Text
     Release-Com $target
    }
    'chart' {
     $chart=$null;$wb=$null;$excel=$null;$sheet=$null
     try{
      $chart=$shape.Chart;$chart.ChartData.Activate();$wb=$chart.ChartData.Workbook;$excel=$wb.Application
      if($null -eq $excelSession){$excelSession=$excel}
      $workbooks=@();for($w=1;$w -le $excel.Workbooks.Count;$w++){$book=$excel.Workbooks.Item($w);$workbooks+=@{name=[string]$book.Name;fullName=[string]$book.FullName};Release-Com $book}
      $report.workbooks=$workbooks
      if($excel.Workbooks.Count -ne 1){throw ('Chart workbook count is '+$excel.Workbooks.Count+': '+($workbooks|ConvertTo-Json -Compress))}
      $excel.Visible=$false;$excel.DisplayAlerts=$false;$sheet=$wb.Worksheets.Item(1)
      for($n=0;$n -lt $op.values.Count;$n++){$sheet.Cells.Item(2,$n+2).Value2=[double]$op.values[$n]}
      $excel.Calculate()
      $last=$sheet.Cells.Item([int]$op.rows,[int]$op.columns).Address($true,$true)
      $sheetName=([string]$sheet.Name).Replace("'","''")
      $chart.SetSourceData(("='"+$sheetName+"'!"+'$A$1:'+$last),2);$chart.Refresh()
      # Refresh before closing; refreshing afterwards can reopen the workbook in Excel.
      $wb.Close($true);Release-Com $wb;$wb=$null
      $edit.expected=@($op.values)
     }finally{
      if($null -ne $wb){try{$wb.Close($false)}catch{}}
      # PowerPoint caches its Excel application: quitting between charts leaves a stale application.
      Release-Com $sheet;Release-Com $wb;Release-Com $chart
     }
    }
   }
   $report.edits+=,$edit;Release-Com $shape
  }
  $pres.Save();$pres.Close();Release-Com $pres;$pres=$null
  $pres=$app.Presentations.Open($copy,$true,$false,$false)
  for($n=0;$n -lt $plan.Count;$n++){
   $op=$plan[$n];$edit=$report.edits[$n];$shape=Edit-Target $op
   switch($op.kind){
    'svg-text' {$edit.actual=[string]$shape.TextFrame.TextRange.Text;$edit.passed=($edit.actual -ceq $edit.expected)}
    'svg-group' {
     # Child edits make PowerPoint recompute the group's bounding box. A stable
     # child's slide coordinate verifies group movement across that normalization.
     $anchor=Group-Anchor $shape $op;$edit.actual=[double]$shape.Left
     $edit.anchorActual=[double]$anchor.Left;$edit.passed=([Math]::Abs($edit.anchorActual-$edit.anchorExpected) -lt .1);Release-Com $anchor
    }
    'svg-image' {$edit.actual=[double]$shape.Left;$edit.passed=([Math]::Abs($edit.actual-$edit.expected) -lt .1)}
    'svg-path' {
     $pts=$shape.Nodes.Item(1).Points;$edit.actual=@([double]$pts.GetValue(1,1),[double]$pts.GetValue(1,2),[int]$shape.Fill.ForeColor.RGB)
     $edit.passed=([Math]::Abs($edit.actual[0]-$edit.x) -lt .1 -and [Math]::Abs($edit.actual[1]-$edit.y) -lt .1 -and $edit.actual[2] -eq $edit.color)
    }
    'text' {$edit.actual=[string]$shape.TextFrame.TextRange.Text;$edit.passed=($edit.actual.Replace("`r","`n") -eq $edit.expected.Replace("`r","`n"))}
    'fit-text-frame' {
     $range=$shape.TextFrame.TextRange;$edit.actual=@([double]$shape.Width,[double]$shape.Height)
     $edit.passed=([string]$range.Text -ceq $edit.text -and $range.BoundLeft+$range.BoundWidth -le $shape.Left+$shape.Width+.5 -and $range.BoundTop+$range.BoundHeight -le $shape.Top+$shape.Height+.5)
     Release-Com $range
    }
    'chart-labels' {
     $chart=$shape.Chart;$edit.passed=$true;$actual=@()
     for($s=1;$s -le $chart.SeriesCollection().Count;$s++){$series=$chart.SeriesCollection($s);$shown=([bool]$series.HasDataLabels);$actual+=$shown;if($shown -ne $edit.expected){$edit.passed=$false};Release-Com $series}
     $edit.actual=$actual;Release-Com $chart
    }
    'table' {$edit.actual=[string]$shape.Table.Cell([int]$op.row,[int]$op.column).Shape.TextFrame.TextRange.Text;$edit.passed=($edit.actual -eq $edit.expected)}
    'image' {$edit.actual=[double]$shape.Left;$edit.passed=([Math]::Abs($edit.actual-$edit.expected) -lt .1)}
    'shape' {$edit.actual=[int]$shape.Fill.ForeColor.RGB;$edit.passed=($edit.actual -eq $edit.expected)}
    'connector' {
     $target=$pres.Slides.Item([int]$op.slide).Shapes.Item([string]$op.target)
     $edit.actual=[double]$target.Top;$edit.reopenedText=[string]$target.TextFrame.TextRange.Text
     $edit.boundBegin=($shape.ConnectorFormat.BeginConnected -eq -1);$edit.boundEnd=($shape.ConnectorFormat.EndConnected -eq -1)
     $edit.afterBox=@([double]$shape.Left,[double]$shape.Top,[double]$shape.Width,[double]$shape.Height)
     $edit.passed=($edit.boundBegin -and $edit.boundEnd -and [Math]::Abs($edit.actual-$edit.expected) -lt .1 -and $edit.reopenedText -eq $edit.targetText -and ($edit.beforeBox -join ',') -ne ($edit.afterBox -join ','))
     Release-Com $target
    }
    'chart' {
     $chart=$shape.Chart;$values=@()
     for($s=1;$s -le $chart.SeriesCollection().Count;$s++){$series=$chart.SeriesCollection($s);$values+=,@($series.Values)[0];Release-Com $series}
     $edit.actual=$values;$edit.passed=($values.Count -eq $edit.expected.Count)
     for($s=0;$s -lt $values.Count;$s++){if([Math]::Abs([double]$values[$s]-[double]$edit.expected[$s]) -gt .0001){$edit.passed=$false}}
     Release-Com $chart
    }
   }
   Release-Com $shape
  }
  Export-Pages 'edited'
  $pres.SaveCopyAs((Join-Path $OutputDir 'edited.pdf'),32)
  if(@($report.edits|Where-Object {-not $_.passed}).Count){throw 'One or more edits failed save/reopen verification.'}
 }
 $report.sourceUnchanged=((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -eq $report.sourceSha256)
 if(-not $report.sourceUnchanged){throw 'Source PPTX changed during rendering.'}
 $report.status='completed'
}catch{$report.error=$_.Exception.Message;$report.errorLocation=$_.ScriptStackTrace}
finally{
 if($null -ne $pres){try{$pres.Close()}catch{$report.cleanupError=$_.Exception.Message};Release-Com $pres}
 if($null -ne $excelSession){try{if($excelSession.Workbooks.Count -eq 0){$excelSession.Quit()}}catch{$report.cleanupError=$_.Exception.Message};Release-Com $excelSession}
 if($null -ne $app){if($owned){try{if($app.Presentations.Count -eq 0){$app.Quit();$quittingOwned=$true}}catch{$report.cleanupError=$_.Exception.Message}};Release-Com $app}
 [GC]::Collect();[GC]::WaitForPendingFinalizers()
 # Wait only for the isolated process we just asked to quit; never terminate a user session.
 if($quittingOwned -and $ownedProcessId){try{Wait-Process -Id $ownedProcessId -Timeout 10 -ErrorAction Stop}catch [System.InvalidOperationException]{}catch [Microsoft.PowerShell.Commands.ProcessCommandException]{}}
 $report.finished=[DateTimeOffset]::Now.ToString('o')
 if($created){
  foreach($file in Get-ChildItem -LiteralPath $OutputDir -File){$report.artifacts+=@{file=$file.Name;sha256=(Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}}
  $report|ConvertTo-Json -Depth 15|Set-Content -LiteralPath (Join-Path $OutputDir 'office-result.json') -Encoding utf8
 }
}
$report|Select-Object status,error,errorLocation,slideCount,version,build,edits|ConvertTo-Json -Depth 8
if($report.status -ne 'completed' -or $report.cleanupError){exit 2}
