$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function Assert-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "Run this installer as Administrator."
    }
}

function New-RandomHex([int]$Bytes = 32) {
    $buffer = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buffer)
    $rng.Dispose()
    return [BitConverter]::ToString($buffer).Replace("-", "").ToLowerInvariant()
}

function Refresh-Path {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machinePath;$userPath"
}

function Read-EnvFile([string]$Path) {
    $values = @{}
    if (Test-Path $Path) {
        foreach ($line in Get-Content $Path) {
            if ($line -match "^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$") {
                $values[$matches[1]] = $matches[2]
            }
        }
    }
    return $values
}

function Wait-ForPostgres([string]$PsqlPath, [int]$Attempts = 30) {
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        $null = & $PsqlPath -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SELECT 1" 2>$null
        if ($LASTEXITCODE -eq 0) { return }
        Start-Sleep -Seconds 2
    }
    throw "PostgreSQL did not become ready on 127.0.0.1:5432 within $($Attempts * 2) seconds."
}

Assert-Administrator
$osInfo = Get-CimInstance Win32_OperatingSystem
if ($osInfo.Caption -match "Windows 10" -and [int]$osInfo.BuildNumber -lt 19045) {
    throw "Windows 10 22H2 (build 19045) or later is required. Update Windows before installing the server."
}
$PackageServerRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$InstallRoot = Join-Path $env:ProgramFiles "TeamActivityMonitor\server"
$DataRoot = Join-Path $env:ProgramData "TeamActivityMonitor\server"
$EnvFile = Join-Path $DataRoot ".env"
New-Item -ItemType Directory -Force -Path $InstallRoot, $DataRoot | Out-Null
Copy-Item -Path (Join-Path $PackageServerRoot "*") -Destination $InstallRoot -Recurse -Force

# Protect the database connection string, logs, and local configuration.
icacls $DataRoot /inheritance:r | Out-Null
icacls $DataRoot /grant:r "SYSTEM:(OI)(CI)F" "BUILTIN\Administrators:(OI)(CI)F" | Out-Null

if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
    throw "Windows Package Manager (winget) is required. Install App Installer from Microsoft Store, then rerun setup."
}

# Install a supported Python runtime only if Python 3.12 is not already available.
$hasPython312 = $false
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py -3.12 -c "import sys" *> $null
    $hasPython312 = ($LASTEXITCODE -eq 0)
}
if (-not $hasPython312) {
    winget install --id Python.Python.3.12 --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "Python 3.12 installation failed." }
    Refresh-Path
}
$PythonExe = (& py -3.12 -c "import sys; print(sys.executable)").Trim()
if (-not (Test-Path $PythonExe)) { throw "Python 3.12 launcher could not locate python.exe." }

# Install PostgreSQL 16 locally. It listens only on loopback; no database port is opened to the LAN.
$PgService = Get-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
$newPostgresInstall = $false
$existingConfig = Read-EnvFile $EnvFile
$PgSuperPassword = $existingConfig["PG_SUPERUSER_PASSWORD"]
if (-not $PgService) {
    $newPostgresInstall = $true
    $PgSuperPassword = New-RandomHex
    # Include upper/lowercase, a digit and a symbol for Windows local password policies.
    $PgServicePassword = "Aa1!" + (New-RandomHex)
    $override = "--mode unattended --unattendedmodeui minimal --superpassword $PgSuperPassword --servicepassword $PgServicePassword --serviceaccount postgres --servicename postgresql-x64-16 --serverport 5432 --disable-components pgAdmin,stackbuilder"
    winget install --id PostgreSQL.PostgreSQL.16 --exact --silent --accept-package-agreements --accept-source-agreements --override $override
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL 16 installation failed." }
    Refresh-Path
    $PgService = Get-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
} elseif (-not $PgSuperPassword) {
    $securePassword = Read-Host "Enter the PostgreSQL postgres-superuser password" -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    try { $PgSuperPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
if (-not $PgService) { throw "PostgreSQL 16 Windows service was not found after installation." }
if ($PgService.Status -ne "Running") { Start-Service -Name $PgService.Name }
$Psql = Join-Path $env:ProgramFiles "PostgreSQL\16\bin\psql.exe"
$Createdb = Join-Path $env:ProgramFiles "PostgreSQL\16\bin\createdb.exe"
if (-not (Test-Path $Psql)) { throw "PostgreSQL command-line tools were not found at $Psql." }

$dbPassword = $existingConfig["DATABASE_PASSWORD"]
if (-not $dbPassword) { $dbPassword = New-RandomHex }
$env:PGPASSWORD = $PgSuperPassword
try {
    Wait-ForPostgres -PsqlPath $Psql
    $roleExists = (& $Psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='team_activity_app'").Trim()
    $dbExists = (& $Psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='team_activity'").Trim()
    if ($roleExists -eq "1") {
        if (-not $existingConfig["DATABASE_PASSWORD"]) {
            throw "A team_activity_app role already exists but this installation has no saved credential. Refusing to change an existing database password."
        }
    } else {
        if ($dbExists -eq "1") {
            throw "A team_activity database already exists without its application role. Refusing to modify an unrecognized database."
        }
        & $Psql -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U postgres -d postgres -c "CREATE ROLE team_activity_app LOGIN PASSWORD '$dbPassword';"
        if ($LASTEXITCODE -ne 0) { throw "Could not create the application database role." }
    }
    if ($dbExists -ne "1") {
        & $Createdb -h 127.0.0.1 -p 5432 -U postgres -O team_activity_app team_activity
        if ($LASTEXITCODE -ne 0) { throw "Could not create the Team Activity Monitor database." }
        $newDatabase = $true
    } else {
        $newDatabase = $false
    }
    if ($newPostgresInstall) {
        # ALTER SYSTEM cannot run inside a multi-command transaction. Issue each
        # setting as its own psql command so PostgreSQL applies it correctly.
        $postgresSettings = @(
            "ALTER SYSTEM SET max_connections = '30'"
            "ALTER SYSTEM SET shared_buffers = '128MB'"
            "ALTER SYSTEM SET work_mem = '4MB'"
            "ALTER SYSTEM SET maintenance_work_mem = '64MB'"
            "ALTER SYSTEM SET effective_cache_size = '512MB'"
        )
        foreach ($setting in $postgresSettings) {
            & $Psql -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U postgres -d postgres -c $setting
            if ($LASTEXITCODE -ne 0) { throw "Could not apply PostgreSQL setting: $setting" }
        }
    }
    if (-not $existingConfig["DATABASE_PASSWORD"]) {
        $secret = New-RandomHex
        if (Test-Path "D:\") { $backupDir = "D:\TeamActivityMonitorBackups" }
        else { $backupDir = Join-Path $DataRoot "backups" }
        $envContent = @(
            "APP_ENV=production"
            "APP_SECRET_KEY=$secret"
            "DATABASE_URL=postgresql+asyncpg://team_activity_app:$dbPassword@127.0.0.1:5432/team_activity"
            "DATABASE_PASSWORD=$dbPassword"
            "PG_SUPERUSER_PASSWORD=$PgSuperPassword"
            "COOKIE_SECURE=true"
            "COOKIE_NAME=activity_session"
            "SESSION_TTL_HOURS=12"
            "SERVER_HOST=127.0.0.1"
            "SERVER_PORT=8765"
            "MAX_SCREENSHOT_BYTES=100000000"
            "RETENTION_DAYS=90"
            "DEVICE_POLL_SECONDS=45"
            "BACKUP_DIR=$backupDir"
            "BACKUP_RETENTION_DAYS=3"
        )
        $envContent | Set-Content -Path $EnvFile -Encoding ascii
    }
    $envLines = @(Get-Content $EnvFile)
    $foundPgSuperPassword = $false
    for ($i = 0; $i -lt $envLines.Count; $i++) {
        if ($envLines[$i] -match "^PG_SUPERUSER_PASSWORD=") {
            $envLines[$i] = "PG_SUPERUSER_PASSWORD=$PgSuperPassword"
            $foundPgSuperPassword = $true
        }
    }
    if (-not $foundPgSuperPassword) {
        $envLines += "PG_SUPERUSER_PASSWORD=$PgSuperPassword"
    }
    $envLines | Set-Content -Path $EnvFile -Encoding ascii
} finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}
if ($newPostgresInstall) {
    Restart-Service -Name $PgService.Name -Force
}
$env:PGPASSWORD = $PgSuperPassword
try {
    Wait-ForPostgres -PsqlPath $Psql
    $listenAddresses = (& $Psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SHOW listen_addresses").Trim()
    if ($listenAddresses -notmatch "^(localhost|127\.0\.0\.1|::1)(,(localhost|127\.0\.0\.1|::1))*$") {
        throw "PostgreSQL must listen on loopback only. Current listen_addresses: $listenAddresses"
    }
} finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}

# Install Python packages in an isolated server environment.
$VenvPython = Join-Path $InstallRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    & $PythonExe -m venv (Join-Path $InstallRoot ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Could not create the server virtual environment." }
}
& $VenvPython -m pip install --disable-pip-version-check --upgrade pip
& $VenvPython -m pip install --disable-pip-version-check -r (Join-Path $InstallRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Server Python dependencies could not be installed." }

$env:TEAM_ACTIVITY_ENV_FILE = $EnvFile
[Environment]::SetEnvironmentVariable("TEAM_ACTIVITY_ENV_FILE", $EnvFile, "Machine")
Push-Location $InstallRoot
try {
    & $VenvPython -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Database migrations failed." }
    if ($newDatabase) {
        $ownerEmail = Read-Host "Enter the private dashboard owner email"
        & $VenvPython (Join-Path $InstallRoot "scripts\bootstrap_owner.py") --email $ownerEmail
        if ($LASTEXITCODE -ne 0) { throw "Owner account setup failed." }
    }
    $service = Get-Service -Name "TeamActivityMonitorServer" -ErrorAction SilentlyContinue
    if (-not $service) {
        & $VenvPython (Join-Path $InstallRoot "windows\service.py") --startup auto install
        if ($LASTEXITCODE -ne 0) { throw "Could not register the Windows server service." }
    } else {
        if ($service.Status -eq "Running") { Stop-Service -Name $service.Name -Force }
    }
    Set-Service -Name "TeamActivityMonitorServer" -StartupType Automatic
    sc.exe failure TeamActivityMonitorServer reset= 86400 actions= restart/5000/restart/15000/restart/60000 | Out-Null
    Start-Service -Name "TeamActivityMonitorServer"
} finally {
    Pop-Location
}

# Daily retention and database backup run as scheduled Windows tasks, not background polling processes.
$BackupDirectory = (Read-EnvFile $EnvFile)["BACKUP_DIR"]
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
icacls $BackupDirectory /inheritance:r | Out-Null
icacls $BackupDirectory /grant:r "SYSTEM:(OI)(CI)F" "BUILTIN\Administrators:(OI)(CI)F" | Out-Null
$RetentionAction = New-ScheduledTaskAction -Execute $VenvPython -Argument "`"$InstallRoot\scripts\run_retention.py`"" -WorkingDirectory $InstallRoot
$RetentionTrigger = New-ScheduledTaskTrigger -Daily -At 3:15AM
$SystemPrincipal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName "TeamActivityMonitorRetention" -Action $RetentionAction -Trigger $RetentionTrigger -Principal $SystemPrincipal -Force | Out-Null

$PowerShell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$BackupScript = Join-Path $InstallRoot "windows\backup-postgres.ps1"
$BackupAction = New-ScheduledTaskAction -Execute $PowerShell -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$BackupScript`" -BackupDirectory `"$BackupDirectory`""
$BackupTrigger = New-ScheduledTaskTrigger -Daily -At 2:30AM
Register-ScheduledTask -TaskName "TeamActivityMonitorBackup" -Action $BackupAction -Trigger $BackupTrigger -Principal $SystemPrincipal -Force | Out-Null

Write-Host ""
Write-Host "Team Activity Monitor server installed."
Write-Host "Local dashboard: http://127.0.0.1:8765/login"
Write-Host "Database: PostgreSQL 16 on loopback only; screenshots stored as BYTEA."
Write-Host "Backups: $BackupDirectory (use a separate physical drive for disaster recovery)."
Write-Host "For private remote access, install/sign in to Tailscale and run server\windows\configure-tailscale.ps1 as Administrator."
