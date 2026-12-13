param(
    [ValidateRange(0.1, 39.0)]
    [double]$SearchSeconds = 39.0
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$a5Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $a5Python)) { throw 'Project .venv is missing. See README.' }
$a5StudyName = 'strong_algorithms_' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
Write-Host ('Public algorithms only; no API/model calls. New study: ' + $a5StudyName)
Write-Host 'B0 + five strategies (+ previous C7 if locally available), five public graphs, 45s cap each.'
Write-Host 'Avoid other CPU-heavy jobs.'
& $a5Python -u -m research.strong_study --name $a5StudyName --seconds $SearchSeconds
if ($LASTEXITCODE -ne 0) { throw ('Study failed; preserve runs/' + $a5StudyName) }
& $a5Python -m research.audit_strong --run ('runs/' + $a5StudyName)
if ($LASTEXITCODE -ne 0) { throw 'Public artifact audit failed.' }
Write-Host ('Completed and audited: runs/' + $a5StudyName + '/summary.csv')
