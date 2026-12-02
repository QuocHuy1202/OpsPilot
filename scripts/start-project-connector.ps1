param(
    [string]$ApiUrl = "http://localhost:18000",
    [string]$Email = "investigator@opspilot.local",
    [string[]]$AllowDir = @("D:\OpsPilot")
)

$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot "..\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

if (-not $env:OPSPILOT_PASSWORD) {
    Write-Host "Set `$env:OPSPILOT_PASSWORD before running start-project-connector.ps1"
    exit 1
}

$dirArgs = @()
foreach ($d in $AllowDir) {
    $dirArgs += "--allow-dir"
    $dirArgs += $d
}

& $python (Join-Path $PSScriptRoot "..\integrations\local-project-connector\project_connector.py") --api-url $ApiUrl --email $Email @dirArgs
