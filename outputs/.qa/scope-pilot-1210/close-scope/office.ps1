param([ValidateSet('word','excel')][string]$Kind)
$ErrorActionPreference='Stop'
$q=$PSScriptRoot
$dest=(Resolve-Path -LiteralPath (Join-Path $q '../../../O4B1-auditoria-operativa-1210')).Path
if($Kind -eq 'word'){
  $doc=$w=$null
  try {
    $w=New-Object -ComObject Word.Application
    $w.Visible=$false;$w.DisplayAlerts=0;$w.AutomationSecurity=3
    $doc=$w.Documents.Open((Join-Path $q 'Informe_tecnico_consolidado.docx'),$false,$true,$false)
    $doc.Repaginate()
    $doc.ExportAsFixedFormat((Join-Path $q 'Informe_tecnico_consolidado.pdf'),17)
  }finally{if($doc){$doc.Close(0)};if($w){$w.Quit(0)}}
}else{
  $x=$original=$edited=$null
  $name='PPmis_Control_57_Codigos_Piloto.xlsx'
  Copy-Item -LiteralPath (Join-Path $dest $name) -Destination (Join-Path $q $name)
  try {
    $x=New-Object -ComObject Excel.Application
    $x.Visible=$false;$x.DisplayAlerts=$false;$x.EnableEvents=$false;$x.AutomationSecurity=3
    $original=$x.Workbooks.Open((Join-Path $q $name),0,$false)
    $edited=$x.Workbooks.Open((Join-Path $q 'updated.xlsx'),0,$true)
    foreach($edit in @('Piloto!F10:G11','Piloto!F15:G15','Pruebas!F20','Pruebas!F22','Ejecuciones!B36:H39')){
      $sh,$address=$edit.Split('!')
      $to=$original.Worksheets.Item($sh).Range($address)
      $from=$edited.Worksheets.Item($sh).Range($address)
      foreach($c in $from.Cells){$r=$original.Worksheets.Item($sh).Cells.Item($c.Row,$c.Column);$r.Value2=[string]$c.Value2}
      $to.WrapText=$true
      [void]$to.EntireRow.AutoFit()
    }
    $x.CalculateFull()
    $original.Save()
  }finally{if($edited){$edited.Close($false)};if($original){$original.Close($false)};if($x){$x.Quit()}}
}
