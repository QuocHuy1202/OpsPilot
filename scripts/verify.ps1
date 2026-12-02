$ErrorActionPreference = "Stop"

Write-Host "=== Validate Compose ==="
docker compose config -q

Write-Host "=== Backend Checks ==="
Push-Location backend
try {
    if (Test-Path ".venv\Scripts\Activate.ps1") { . .\.venv\Scripts\Activate.ps1 }
    ruff check app tests
    ruff format --check app tests
    mypy app
    pytest
} finally {
    Pop-Location
}

Write-Host "=== Frontend Checks ==="
Push-Location frontend
try {
    npm run lint
    npm run format:check
    npm run typecheck
    npm run build
} finally {
    Pop-Location
}
