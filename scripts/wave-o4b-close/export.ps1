$ErrorActionPreference='Stop'
$base=Join-Path $PSScriptRoot '../../outputs/wave-o4b-close-20261204'
$source=(Resolve-Path -LiteralPath (Join-Path $base 'P&Pmis_Wave_O4B_CLOSE_Informe_Tecnico.docx')).Path
$pdf=[IO.Path]::ChangeExtension($source,'.pdf')
$word=$doc=$null
try {
    $word=New-Object -ComObject Word.Application
    $word.Visible=$false
    $word.DisplayAlerts=0
    $word.AutomationSecurity=3
    $doc=$word.Documents.Open($source,$false,$true,$false)
    $doc.Repaginate()
    $doc.ExportAsFixedFormat($pdf,17)
} finally {
    if ($doc) {$doc.Close(0)}
    if ($word) {$word.Quit(0)}
}
