$ErrorActionPreference = "Stop"

Write-Host "=== Starting OpsPilot Stack ==="
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Docker CLI not found. Install Docker Desktop before starting OpsPilot."
    exit 1
}

if (-not (Test-Path ".env")) {
    if (Test-Path ".env.example") {
        Copy-Item ".env.example" ".env"
        Write-Host "Created .env from .env.example"
    } else {
        Write-Error "Missing .env and .env.example"
        exit 1
    }
}

docker compose up -d

Write-Host "Waiting for API readiness (/health/ready)..."
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://localhost:18000/health/ready" -TimeoutSec 2
        if ($resp.status -eq "ready") {
            $ready = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 2
    }
}

if (-not $ready) {
    Write-Error "OpsPilot API did not become ready in time. Check 'docker compose logs api'."
    exit 1
}

& (Join-Path $PSScriptRoot "check-antigravity-runtime.ps1")

Write-Host ""
Write-Host "OpsPilot is READY:"
Write-Host "  AI Assistant : http://localhost:15173/assistant"
Write-Host "  Monitoring   : http://localhost:15173/monitoring"
Write-Host "  Frontend UI  : http://localhost:15173"
Write-Host "  Backend API  : http://localhost:18000/api/docs"
Write-Host "  MCP Agent    : http://localhost:18000/api/v1/workspaces/<WORKSPACE_ID>/mcp/agent"
Write-Host "  Scheduler    : Active inside investigation worker (deterministic monitoring & scheduled jobs)"
Write-Host "  Note: If agy/codex CLI is NOT_INSTALLED, use 'antigravity_interactive' via Antigravity IDE MCP."
