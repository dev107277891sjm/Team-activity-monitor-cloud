$ErrorActionPreference = "Stop"
$ServerRoot = Join-Path $env:ProgramFiles "TeamActivityMonitor\server"
$EnvFile = Join-Path $env:ProgramData "TeamActivityMonitor\server\.env"
$Python = Join-Path $ServerRoot ".venv\Scripts\python.exe"
$RetentionScript = Join-Path $ServerRoot "scripts\run_retention.py"

if (-not (Test-Path $EnvFile)) { throw "Server environment file was not found: $EnvFile" }
if (-not (Test-Path $Python)) { throw "Server virtual-environment Python was not found: $Python" }
if (-not (Test-Path $RetentionScript)) { throw "Retention script was not found: $RetentionScript" }

$env:TEAM_ACTIVITY_ENV_FILE = $EnvFile
Push-Location $ServerRoot
try {
    & $Python $RetentionScript
    if ($LASTEXITCODE -ne 0) { throw "90-day retention cleanup failed." }
} finally {
    Pop-Location
}
