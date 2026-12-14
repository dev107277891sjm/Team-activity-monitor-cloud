param(
    [string]$BackupDirectory = "$env:ProgramData\TeamActivityMonitor\backups"
)
$ErrorActionPreference = "Stop"
$EnvFile = Join-Path $env:ProgramData "TeamActivityMonitor\server\.env"
if (-not (Test-Path $EnvFile)) { throw "Server environment file was not found: $EnvFile" }
$settings = @{}
foreach ($line in Get-Content $EnvFile) {
    if ($line -match "^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$") {
        $settings[$matches[1]] = $matches[2]
    }
}
$PsqlDirectory = Join-Path $env:ProgramFiles "PostgreSQL\16\bin"
$PgDump = Join-Path $PsqlDirectory "pg_dump.exe"
if (-not (Test-Path $PgDump)) { throw "pg_dump.exe was not found." }
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$target = Join-Path $BackupDirectory "team-activity-$timestamp.dump"
$env:PGPASSWORD = $settings["DATABASE_PASSWORD"]
try {
    & $PgDump -h 127.0.0.1 -p 5432 -U team_activity_app -d team_activity -F c -Z 3 -f $target
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL backup failed." }
} finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}
$retentionDays = 3
if ($settings.ContainsKey("BACKUP_RETENTION_DAYS")) {
    $retentionDays = [Math]::Max(1, [int]$settings["BACKUP_RETENTION_DAYS"])
}
Get-ChildItem $BackupDirectory -Filter "team-activity-*.dump" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$retentionDays) } |
    Remove-Item -Force
Write-Host "Database backup completed: $target"
