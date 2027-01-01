$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[run-brain] Creating .venv..."
    python -m venv .venv
    & ".venv\Scripts\python.exe" -m pip install -r requirements.txt
}

Write-Host "[run-brain] Starting Throne of Blocks brain..."
& ".venv\Scripts\python.exe" -m brain.main