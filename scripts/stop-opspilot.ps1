$ErrorActionPreference = "Stop"
Write-Host "=== Gracefully stopping OpsPilot (preserving persistent volumes) ==="
docker compose stop
Write-Host "OpsPilot services stopped. Persistent PostgreSQL & Redis volumes preserved."
