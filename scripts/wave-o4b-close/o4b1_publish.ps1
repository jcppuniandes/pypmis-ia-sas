$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$py=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
$node=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
$plugins=Join-Path $env:USERPROFILE '.codex/plugins/cache/openai-primary-runtime'
$dir=Join-Path $root 'outputs/wave-o4b1-20261210'
$qa=Join-Path $root 'outputs/.qa/o4b1-1210'
$doc=Join-Path $dir 'Informe_tecnico_O4B1.docx'
$pdf=[IO.Path]::ChangeExtension($doc,'.pdf')
function Checked { if($LASTEXITCODE){throw "Falló el proceso: $LASTEXITCODE"} }
& $py -X utf8 "$PSScriptRoot/o4b1_delivery.py"; Checked
& $node "$PSScriptRoot/o4b1_matrix.mjs"; Checked
$sheet=Join-Path $plugins 'spreadsheets/26.1130.10127/skills/spreadsheets/container_tools'
$xlsx=Join-Path $dir 'Matriz_O4B1.xlsx'
& $py -c "import os,runpy,sys; sys.argv=sys.argv[1:]; os.fchmod=getattr(os,'fchmod',lambda fd,mode:None); runpy.run_path(sys.argv[0],run_name='__main__')" "$sheet/set_default_font.py" $xlsx --calculation-only; Checked
& $py "$sheet/check_formulas.py" $xlsx; Checked
& $py (Join-Path $plugins 'documents/26.1130.10127/skills/documents/render_docx.py') $doc --output_dir "$qa/render" --emit_pdf
if($LASTEXITCODE){
  $w=$d=$null
  try{$w=New-Object -ComObject Word.Application;$w.Visible=$false;$w.DisplayAlerts=0;$w.AutomationSecurity=3
    $d=$w.Documents.Open($doc,$false,$true,$false);$d.Repaginate();$d.ExportAsFixedFormat($pdf,17)
  }finally{if($d){$d.Close(0)};if($w){$w.Quit(0)}}
}else{Copy-Item -LiteralPath "$qa/render/Informe_tecnico_O4B1.pdf" -Destination $pdf}
& $py -c "import pypdfium2 as pdf,sys; doc=pdf.PdfDocument(sys.argv[1]); print('pages',len(doc)); [p.render(scale=1).to_pil().save(sys.argv[2]+'/word-'+str(i+1)+'.png') for i,p in enumerate(doc)]" $pdf $qa; Checked
& $py "$PSScriptRoot/o4b1_delivery.py" bundle; Checked
& $py -m zipfile -t "$dir/Evidencia_O4B1.zip"; Checked
