param([string]$InputPptx,[string]$OutputPptx)
$ErrorActionPreference='Stop'
if (Get-Process POWERPNT -ErrorAction SilentlyContinue) { throw 'Existing PowerPoint session retained; desktop-save check not started' }
$app=$null;$deck=$null
try {
  $app=New-Object -ComObject PowerPoint.Application
  $deck=$app.Presentations.Open($InputPptx,0,0,0)
  $title=$deck.Slides.Item(1).Shapes.Item('headline')
  $title.TextFrame.TextRange.Text='PowerPoint 桌面修改标题'
  $shape=$deck.Slides.Item(1).Shapes.AddShape(9,660,330,160,80)
  $shape.Name='office_preserved_ellipse'
  $text=$deck.Slides.Item(1).Shapes.AddTextbox(1,70,400,480,45)
  $text.Name='office_added_text';$text.TextFrame.TextRange.Text='桌面新增说明，继续精修时保留'
  $deck.SaveAs($OutputPptx,24)
  Write-Output 'Desktop PowerPoint save completed'
} finally {
  if ($deck) { $deck.Close();[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($deck) }
  if ($app) { $app.Quit();[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) }
}
