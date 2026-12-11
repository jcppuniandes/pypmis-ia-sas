$ErrorActionPreference='Stop'
$qa=$PSScriptRoot
$py=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
& $py -X utf8 "$qa/pilot_delivery.py"
if($LASTEXITCODE){throw 'No se cumplen las puertas de evidencia'}
$d=$w=$null
try {
 $w=New-Object -ComObject Word.Application
 $w.Visible=$false;$w.DisplayAlerts=0;$w.AutomationSecurity=3
 $d=$w.Documents.Open("$qa/Informe_tecnico_consolidado.docx",$false,$true,$false)
 $d.Repaginate()
 $d.ExportAsFixedFormat("$qa/Informe_tecnico_consolidado.pdf",17)
}finally{if($d){$d.Close(0)};if($w){$w.Quit(0)}}
& $py -c "import pypdfium2 as pdf,sys;from pathlib import Path;q=Path(sys.argv[1]);d=pdf.PdfDocument(q/'Informe_tecnico_consolidado.pdf');print(len(d));[page.render(scale=1).to_pil().save(q/f'pagina-{n+1}.png') for n,page in enumerate(d)]" $qa
if($LASTEXITCODE){throw 'Fallo en paginación'}
