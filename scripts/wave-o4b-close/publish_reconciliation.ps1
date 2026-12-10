# Run only after the full suite has finished. Never edit the historical delivery.
$ErrorActionPreference='Stop'
$repo=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$python=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
$node=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
$package=Join-Path $env:USERPROFILE '.codex/plugins/cache/openai-primary-runtime'
$docTools=Join-Path $package 'documents/26.1130.10127/skills/documents'
$sheetTools=Join-Path $package 'spreadsheets/26.1130.10127/skills/spreadsheets/container_tools'
$dir=Join-Path $repo 'outputs/wave-o4b-revalidation-20261210'
$qa=Join-Path $repo 'outputs/.qa/wave-o4b-close-20261204/release/reconciliation-final-1210'
$docx=Join-Path $dir 'Informe_tecnico_O4B_Revalidacion.docx'
$pdf=[IO.Path]::ChangeExtension($docx,'.pdf')
$xlsx=Join-Path $dir 'P&Pmis_Wave_O4B_Maintenance_Work_Management_Traceability.xlsx'
function Checked {if($LASTEXITCODE -ne 0){throw "Proceso fallido: $LASTEXITCODE"}}
& $python -X utf8 (Join-Path $PSScriptRoot 'reconciliation.py'); Checked
& $python -X utf8 (Join-Path $PSScriptRoot 'reconciliation_report.py'); Checked
& $node (Join-Path $PSScriptRoot 'reconciliation_matrix.mjs'); Checked
# Windows lacks fchmod(fd); restore the original file's mode by path after replacement.
& $python -c "import os,runpy,stat,sys; sys.argv=sys.argv[1:]; path=sys.argv[1]; mode=stat.S_IMODE(os.stat(path).st_mode); os.fchmod=getattr(os,'fchmod',lambda fd,mode: None); runpy.run_path(sys.argv[0],run_name='__main__'); os.chmod(path,mode)" (Join-Path $sheetTools 'set_default_font.py') $xlsx --calculation-only; Checked
& $python (Join-Path $sheetTools 'check_formulas.py') $xlsx; Checked
& $python (Join-Path $docTools 'render_docx.py') $docx --output_dir "$qa/word-render" --emit_pdf
if($LASTEXITCODE -eq 0){
    Copy-Item -LiteralPath "$qa/word-render/Informe_tecnico_O4B_Revalidacion.pdf" -Destination $pdf
}else{
    $word=$doc=$null
    try{
        $word=New-Object -ComObject Word.Application
        $word.Visible=$false
        $word.DisplayAlerts=0
        $word.AutomationSecurity=3
        $doc=$word.Documents.Open($docx,$false,$true,$false)
        $doc.Repaginate()
        $doc.ExportAsFixedFormat($pdf,17)
    }finally{
        if($doc){$doc.Close(0)}
        if($word){$word.Quit(0)}
    }
    & pdftoppm -r 105 -png $pdf "$qa/word-page"; Checked
}
& $python -X utf8 (Join-Path $PSScriptRoot 'check_reconciliation.py'); Checked
