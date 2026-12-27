# One-time setup for reviewers on Windows PowerShell. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1            # minimum versions
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Locked    # exact tested versions
# Creates .venv, installs dependencies, creates .env, checks the data pack, runs the tests and the offline
# verification. No API key is needed. The experiment scripts (experiments/*.sh) need bash (Git Bash or WSL).
param([switch]$Locked)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:PYTHONUTF8 = "1"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
$req = if ($Locked) { "requirements-lock.txt" } else { "requirements.txt" }

if (-not (Test-Path .venv)) {
    Write-Host "== creating .venv"
    python -m venv .venv
}
$py = Join-Path ".venv" "Scripts\python.exe"

Write-Host "== installing $req"
& $py -m pip install --upgrade pip -q
& $py -m pip install -r $req -q
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "== created .env from .env.example (add GEMINI_API_KEY only if you want live runs)"
}

$data = if ($env:VAIDH_DATA) { $env:VAIDH_DATA } else { "VAIDH_Agentic_AI_Data_230" }
if (-not (Test-Path (Join-Path $data "verify_data.py"))) {
    throw "Data pack not found at $data. Place the supplied VAIDH_Agentic_AI_Data_230 folder in the repository root, or set VAIDH_DATA."
}
Write-Host "== checking the data pack"
& $py (Join-Path $data "verify_data.py")
if ($LASTEXITCODE -ne 0) { throw "data pack check failed" }

Write-Host "== unit tests"
& $py -m pytest tests -q
if ($LASTEXITCODE -ne 0) { throw "unit tests failed" }

Write-Host "== offline verification (re-scores the committed runs; no model calls)"
& $py scripts\verify_offline.py
if ($LASTEXITCODE -ne 0) { throw "offline verification failed" }

Write-Host ""
Write-Host "Setup done. Next:"
Write-Host "  .venv\Scripts\Activate.ps1"
Write-Host "  python scripts\smoke_offline.py      # end-to-end runs with the scripted model, no key"
Write-Host "  python -m streamlit run app.py       # the application"
