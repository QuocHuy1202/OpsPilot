$ErrorActionPreference = "Continue"
Write-Host "=== OpsPilot Service Status ==="
docker compose ps

Write-Host "`n=== API Health & Readiness ==="
try {
    Invoke-RestMethod -Uri "http://localhost:18000/health/live" -TimeoutSec 3 | ConvertTo-Json -Compress
    Invoke-RestMethod -Uri "http://localhost:18000/health/ready" -TimeoutSec 3 | ConvertTo-Json -Compress
} catch {
    Write-Host "API unreachable at http://localhost:18000"
}

Write-Host "`n=== Local Agent Runtime Probe ==="
& (Join-Path $PSScriptRoot "check-antigravity-runtime.ps1")
