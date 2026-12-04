param([Parameter(Mandatory=$true)][string]$Source, [Parameter(Mandatory=$true)][string]$RenderName)
$ErrorActionPreference = 'Stop'
$taskRepo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$taskResolved = (Resolve-Path -LiteralPath $Source).Path
$taskOutputRoot = [IO.Path]::GetFullPath((Join-Path $taskRepo 'outputs\wave-o4b-maintenance-management-20261129'))
if (-not $taskResolved.StartsWith($taskOutputRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or [IO.Path]::GetExtension($taskResolved) -ne '.docx') { throw 'Expected the O4B output DOCX only' }
if ($RenderName -notmatch '^[A-Za-z0-9-]+$') { throw 'Expected a bounded render identifier' }
$taskQa = Join-Path $taskRepo 'outputs\.qa\wave-o4b-20261129'
$taskDir = Join-Path $taskQa $RenderName
New-Item -ItemType Directory -Path $taskDir -Force | Out-Null
$taskPdf = Join-Path $taskDir ([IO.Path]::GetFileNameWithoutExtension($taskResolved) + '.pdf')
if (Test-Path -LiteralPath $taskPdf) { throw 'Preserve the previous export' }
$taskSha = (Get-FileHash -LiteralPath $taskResolved).Hash.ToLowerInvariant()
$taskWord = $taskDoc = $null
$taskOwns = $false
try {
    $taskWord = New-Object -ComObject Word.Application
    if ($taskWord.Documents.Count -ne 0) { throw 'Will not touch open Word documents' }
    $taskOwns = $true
    $taskWord.Visible = $false
    $taskWord.DisplayAlerts = 0
    $taskWord.AutomationSecurity = 3
    $taskDoc = $taskWord.Documents.Open($taskResolved, $false, $true, $false)
    $taskDoc.Fields.Update() | Out-Null
    $taskDoc.Repaginate()
    $taskDoc.ExportAsFixedFormat($taskPdf, 17)
    if ((Get-FileHash -LiteralPath $taskResolved).Hash.ToLowerInvariant() -ne $taskSha) { throw 'DOCX source changed' }
    $taskProof = @{input_docx_sha256=$taskSha;output_pdf_sha256=(Get-FileHash -LiteralPath $taskPdf).Hash.ToLowerInvariant();pages=$taskDoc.ComputeStatistics(2)}
    [IO.File]::WriteAllText($taskPdf + '.export.json', ($taskProof | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
    $taskProof | ConvertTo-Json -Compress
} finally {
    if ($null -ne $taskDoc) { $taskDoc.Close(0);[Runtime.InteropServices.Marshal]::FinalReleaseComObject($taskDoc) | Out-Null }
    if ($null -ne $taskWord) {
        if ($taskOwns -and $taskWord.Documents.Count -eq 0) { $taskWord.Quit() }
        [Runtime.InteropServices.Marshal]::FinalReleaseComObject($taskWord) | Out-Null
    }
}
