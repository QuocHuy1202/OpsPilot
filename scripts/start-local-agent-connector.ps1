param(
    [string]$ApiUrl = "http://localhost:18000",
    [string]$Email = "investigator@opspilot.local"
)

if (-not $env:OPSPILOT_PASSWORD) {
    Write-Error "Set `$env:OPSPILOT_PASSWORD before starting the connector."
    exit 2
}

$python = Join-Path $PSScriptRoot "..\backend\.venv\Scripts\python.exe"
$connector = Join-Path $PSScriptRoot "..\integrations\local-agent-connector\connector.py"
& $python $connector --api-url $ApiUrl --email $Email
