param(
    [ValidateSet('smoke', 'full5', 'strong')]
    [string]$Mode = 'smoke'
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$a5Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $a5Python)) {
    throw 'Project virtual environment missing. See README installation commands.'
}
$a5Protocol = 'research/protocol.' + $Mode + '.json'
$a5Plan = Get-Content -LiteralPath (Join-Path $PSScriptRoot $a5Protocol) -Raw | ConvertFrom-Json
if ($Mode -in @('full5', 'strong')) {
    if ($a5Plan.repeats -ne 1 -or $a5Plan.requests_per_arm -ne 8 -or
        (($a5Plan.graph_names -join ',') -ne 'pub0,pub1,pub2,pub3,pub4') -or
        $a5Plan.reasoning_effort -ne 'low' -or $a5Plan.max_output_tokens -ne 32768) {
        throw 'Full5 protocol differs from the agreed configuration. Review before starting.'
    }
}
Write-Host 'Checking official Harness end-to-end against a local mock API (no paid model request)...'
& $a5Python -u -m research.probe_transport
if ($LASTEXITCODE -ne 0) { throw 'Local Harness transport check failed. Do not start paid model calls; ask Codex to inspect .runtime/transport-*.' }
$a5PreviousKey = $env:DEEPSEEK_API_KEY
$a5PreviousBase = $env:DEEPSEEK_BASE_URL
try {
    if (-not $env:DEEPSEEK_API_KEY) {
        $a5Secret = Read-Host 'Enter DeepSeek official API key (hidden input)' -AsSecureString
        $env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new('', $a5Secret).Password
        $a5Secret.Dispose()
    }
    if (-not $env:DEEPSEEK_API_KEY) { throw 'Empty API key; nothing was started.' }
    # This entrypoint is for the official service. No silent third-party endpoint.
    $env:DEEPSEEK_BASE_URL = 'https://api.deepseek.com/anthropic'
    $a5CheckLines = & $a5Python -m research.doctor --check-api
    if ($LASTEXITCODE -ne 0) { throw 'Environment check failed.' }
    $a5Check = ($a5CheckLines -join "`n") | ConvertFrom-Json
    Write-Host ('Authentication: ' + $a5Check.authentication)
    if ($a5Check.authentication -ne 'ok') {
        throw 'Authentication failed. Verify the official API key; no model generation was started.'
    }
    if ($a5Check.model_ids -notcontains 'deepseek-flash') {
        throw 'deepseek-flash is not listed for this account. No model generation was started.'
    }
    $a5CampaignName = 'deepseek_' + $Mode + '_' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
    Write-Host ('Starting: ' + $a5CampaignName)
    Write-Host ('3 groups x ' + $a5Plan.repeats + ' study per group x ' + $a5Plan.requests_per_arm + ' proposal slots; graphs: ' + ($a5Plan.graph_names -join ', '))
    Write-Host ('Model: ' + $a5Plan.model + '; effort: ' + $a5Plan.reasoning_effort + '; max output: ' + $a5Plan.max_output_tokens)
    Write-Host 'No hidden data. Requests consume API balance. Keep this terminal open and the computer awake.'
    & $a5Python -u -m research.campaign --name $a5CampaignName --protocol $a5Protocol --backend harness
    if ($LASTEXITCODE -ne 0) {
        throw ('Campaign stopped. Keep its logs; do not overwrite or silently resume: campaigns/' + $a5CampaignName)
    }
    & $a5Python -m research.audit --campaign ('campaigns/' + $a5CampaignName)
    if ($LASTEXITCODE -ne 0) { throw 'Audit failed. Do not treat this run as a verified experiment.' }
    Write-Host ('Completed and audited. Results: campaigns/' + $a5CampaignName + '/summary.csv')
    Write-Host ('Send the campaign NAME or error message to Codex; never send your API key.')
}
finally {
    # Never persist credentials into a file, registry entry, or experiment metadata.
    $env:DEEPSEEK_API_KEY = $a5PreviousKey
    $env:DEEPSEEK_BASE_URL = $a5PreviousBase
    Remove-Variable a5PreviousKey -ErrorAction SilentlyContinue
}
