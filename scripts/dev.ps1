# Unified local dev launcher for SlideScan AI Studio (Windows PowerShell)
param(
    [switch]$VerifyFirst
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PyBin = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"

if ($VerifyFirst) {
    Write-Host "Running unified verification harness before startup..." -ForegroundColor Cyan
    & $PyBin (Join-Path $RepoRoot "scripts\verify_all.py") --quick
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Starting Backend (http://localhost:8000) and Frontend (http://localhost:3000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "& '$PyBin' -m uvicorn main:app --app-dir '$RepoRoot\backend' --host 0.0.0.0 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "npm --prefix '$RepoRoot\frontend' run dev"
