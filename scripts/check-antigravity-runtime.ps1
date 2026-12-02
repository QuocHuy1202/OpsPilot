$ErrorActionPreference = "Continue"
Write-Host "=== OpsPilot Antigravity & Codex Runtime Probe ==="
$ideProduct = Join-Path $env:LOCALAPPDATA "Programs\Antigravity IDE\resources\app\product.json"
if (Test-Path $ideProduct) {
    Write-Host "Antigravity IDE: INSTALLED ($ideProduct)"
    Select-String -Path $ideProduct -Pattern '"version"|"nameShort"'
} else {
    Write-Host "Antigravity IDE: NOT_FOUND"
}

$agy = Get-Command agy -ErrorAction SilentlyContinue
Write-Host "Antigravity CLI (agy): $(if ($agy) { $agy.Source } else { 'NOT_INSTALLED' })"

$codex = Get-Command codex -ErrorAction SilentlyContinue
Write-Host "Codex CLI (codex): $(if ($codex) { $codex.Source } else { 'NOT_INSTALLED' })"
