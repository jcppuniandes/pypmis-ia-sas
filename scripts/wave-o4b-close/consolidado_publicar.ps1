param([Parameter(Mandatory=$true)][string]$PromptPdf)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$runtime=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies'
$pkg=Join-Path $env:USERPROFILE '.codex/plugins/cache/openai-primary-runtime'
$py="$runtime/python/python.exe"
$qa="$root/outputs/.qa/auditoria-operativa-1210"
$dir="$root/outputs/O4B1-auditoria-operativa-1210"
$doc="$dir/Informe_tecnico_consolidado.docx"
$pdf="$dir/Informe_tecnico_consolidado.pdf"
function Checked {if($LASTEXITCODE){throw "Proceso fallido: $LASTEXITCODE"}}
& $py -X utf8 "$PSScriptRoot/consolidado_operativo.py" $PromptPdf;Checked
& "$runtime/node/bin/node.exe" "$PSScriptRoot/consolidado_operativo.mjs";Checked
$sheet="$pkg/spreadsheets/26.1130.10127/skills/spreadsheets/container_tools"
& $py -c "import os,runpy,sys;sys.argv=sys.argv[1:];os.fchmod=getattr(os,'fchmod',lambda fd,mode:None);runpy.run_path(sys.argv[0],run_name='__main__')" "$sheet/set_default_font.py" "$dir/Matriz_auditoria.xlsx" --font Arial --middle;Checked
& $py "$sheet/check_formulas.py" "$dir/Matriz_auditoria.xlsx";Checked
& $py "$pkg/documents/26.1130.10127/skills/documents/render_docx.py" $doc --output_dir "$qa/render" --emit_pdf
if($LASTEXITCODE){
 $w=$d=$null
 try{$w=New-Object -ComObject Word.Application;$w.Visible=$false;$w.DisplayAlerts=0;$w.AutomationSecurity=3;$d=$w.Documents.Open($doc,$false,$true,$false);$d.Repaginate();$d.ExportAsFixedFormat($pdf,17)}finally{if($d){$d.Close(0)};if($w){$w.Quit(0)}}
}else{Copy-Item -LiteralPath "$qa/render/Informe_tecnico_consolidado.pdf" -Destination $pdf}
& $py -c "import pypdfium2 as pdf,sys;d=pdf.PdfDocument(sys.argv[1]);print('pages',len(d));[p.render(scale=1).to_pil().save(sys.argv[2]+'/page-'+str(i+1)+'.png') for i,p in enumerate(d)]" $pdf $qa;Checked
Get-FileHash -Algorithm SHA256 -LiteralPath $doc,$pdf,"$dir/Matriz_auditoria.xlsx","$dir/Evidencia.zip" | Select @{N='Archivo';E={Split-Path $_.Path -Leaf}},Hash | ConvertTo-Json | Out-File "$dir/Manifiesto.json" -Encoding utf8
