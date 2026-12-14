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

function New-RandomServicePassword {
    # Meet Windows password-complexity policies while retaining high entropy.
    return "Aa1!" + (New-RandomHex -Bytes 28)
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

function Write-EnvFile([string]$Path, [System.Collections.IDictionary]$Values) {
    $lines = @()
    foreach ($key in $Values.Keys) {
        $lines += "$key=$($Values[$key])"
    }
    $lines | Set-Content -Path $Path -Encoding ascii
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

# The Windows service runs as LocalSystem, so Python must be installed machine-wide.
$PythonExe = $null
$MachinePython = Join-Path $env:ProgramFiles "Python312\python.exe"
if (Test-Path $MachinePython) {
    $PythonExe = $MachinePython
} elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
    $candidateOutput = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $candidateOutput) {
        $candidate = [string]($candidateOutput | Select-Object -First 1)
        $candidate = $candidate.Trim()
        if ($candidate.StartsWith($env:ProgramFiles, [StringComparison]::OrdinalIgnoreCase)) {
            $PythonExe = $candidate
        }
    }
}
if (-not $PythonExe) {
    winget install --id Python.Python.3.12 --exact --scope machine --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "Machine-wide Python 3.12 installation failed." }
    Refresh-Path
    if (Test-Path $MachinePython) {
        $PythonExe = $MachinePython
    } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $candidateOutput = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $candidateOutput) {
            $candidate = [string]($candidateOutput | Select-Object -First 1)
            $candidate = $candidate.Trim()
            if ($candidate.StartsWith($env:ProgramFiles, [StringComparison]::OrdinalIgnoreCase)) {
                $PythonExe = $candidate
            }
        }
    }
}
if (-not $PythonExe -or -not (Test-Path $PythonExe)) {
    throw "A machine-wide 64-bit Python 3.12 installation is required for the Windows server service."
}

# Persist all generated credentials before installing PostgreSQL or creating its role/database.
# This makes a partially completed installation safe to resume.
$PgService = Get-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
$newPostgresInstall = -not [bool]$PgService
$existingConfig = Read-EnvFile $EnvFile
$hadSavedDbPassword = -not [string]::IsNullOrWhiteSpace($existingConfig["DATABASE_PASSWORD"])
$PgSuperPassword = $existingConfig["PG_SUPERUSER_PASSWORD"]
if ($newPostgresInstall -and -not $PgSuperPassword) {
    $PgSuperPassword = New-RandomHex
} elseif (-not $newPostgresInstall -and -not $PgSuperPassword) {
    $securePassword = Read-Host "Enter the PostgreSQL postgres-superuser password" -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    try { $PgSuperPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
$dbPassword = $existingConfig["DATABASE_PASSWORD"]
if (-not $dbPassword) { $dbPassword = New-RandomHex }
$appSecret = $existingConfig["APP_SECRET_KEY"]
if (-not $appSecret) { $appSecret = New-RandomHex }
$backupDir = $existingConfig["BACKUP_DIR"]
if (-not $backupDir) {
    if (Test-Path "D:\") { $backupDir = "D:\TeamActivityMonitorBackups" }
    else { $backupDir = Join-Path $DataRoot "backups" }
}
$appEnv = $existingConfig["APP_ENV"]; if (-not $appEnv) { $appEnv = "production" }
$cookieSecure = $existingConfig["COOKIE_SECURE"]; if (-not $cookieSecure) { $cookieSecure = "true" }
$cookieName = $existingConfig["COOKIE_NAME"]; if (-not $cookieName) { $cookieName = "activity_session" }
$sessionTtl = $existingConfig["SESSION_TTL_HOURS"]; if (-not $sessionTtl) { $sessionTtl = "12" }
$serverPort = $existingConfig["SERVER_PORT"]; if (-not $serverPort) { $serverPort = "8765" }
$maxScreenshotBytes = $existingConfig["MAX_SCREENSHOT_BYTES"]; if (-not $maxScreenshotBytes) { $maxScreenshotBytes = "100000000" }
$retentionDays = $existingConfig["RETENTION_DAYS"]; if (-not $retentionDays) { $retentionDays = "90" }
$devicePollSeconds = $existingConfig["DEVICE_POLL_SECONDS"]; if (-not $devicePollSeconds) { $devicePollSeconds = "45" }
$backupRetentionDays = $existingConfig["BACKUP_RETENTION_DAYS"]; if (-not $backupRetentionDays) { $backupRetentionDays = "3" }
$envValues = [ordered]@{
    APP_ENV = $appEnv
    APP_SECRET_KEY = $appSecret
    DATABASE_URL = "postgresql+asyncpg://team_activity_app:$dbPassword@127.0.0.1:5432/team_activity"
    DATABASE_PASSWORD = $dbPassword
    PG_SUPERUSER_PASSWORD = $PgSuperPassword
    COOKIE_SECURE = $cookieSecure
    COOKIE_NAME = $cookieName
    SESSION_TTL_HOURS = $sessionTtl
    SERVER_HOST = "127.0.0.1"
    SERVER_PORT = $serverPort
    MAX_SCREENSHOT_BYTES = $maxScreenshotBytes
    RETENTION_DAYS = $retentionDays
    DEVICE_POLL_SECONDS = $devicePollSeconds
    BACKUP_DIR = $backupDir
    BACKUP_RETENTION_DAYS = $backupRetentionDays
}
foreach ($key in $existingConfig.Keys) {
    if ($envValues.Keys -notcontains $key) { $envValues[$key] = $existingConfig[$key] }
}
Write-EnvFile $EnvFile $envValues
$existingConfig = Read-EnvFile $EnvFile

if ($newPostgresInstall) {
    $PgServicePassword = New-RandomServicePassword
    $override = "--mode unattended --unattendedmodeui minimal --superpassword $PgSuperPassword --servicepassword $PgServicePassword --serverport 5432 --disable-components pgAdmin,stackbuilder"
    winget install --id PostgreSQL.PostgreSQL.16 --exact --silent --accept-package-agreements --accept-source-agreements --override $override
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL 16 installation failed." }
    Refresh-Path
    $PgService = Get-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
}
if (-not $PgService) { throw "PostgreSQL 16 Windows service was not found after installation." }
if ($PgService.Status -ne "Running") { Start-Service -Name $PgService.Name }
$Psql = Join-Path $env:ProgramFiles "PostgreSQL\16\bin\psql.exe"
$Createdb = Join-Path $env:ProgramFiles "PostgreSQL\16\bin\createdb.exe"
if (-not (Test-Path $Psql)) { throw "PostgreSQL command-line tools were not found at $Psql." }

$env:PGPASSWORD = $PgSuperPassword
try {
    $roleExists = (& $Psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='team_activity_app'").Trim()
    if ($LASTEXITCODE -ne 0) { throw "Could not query PostgreSQL roles. Check the saved postgres-superuser password." }
    $dbExists = (& $Psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='team_activity'").Trim()
    if ($LASTEXITCODE -ne 0) { throw "Could not query PostgreSQL databases." }
    if ($roleExists -eq "1") {
        if (-not $hadSavedDbPassword) {
            throw "A team_activity_app role already exists but this installation had no saved credential. Refusing to modify an unrecognized database role."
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
    }
    if ($newPostgresInstall) {
        & $Psql -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U postgres -d postgres -c "ALTER SYSTEM SET max_connections = '30'; ALTER SYSTEM SET shared_buffers = '128MB'; ALTER SYSTEM SET work_mem = '4MB'; ALTER SYSTEM SET maintenance_work_mem = '64MB'; ALTER SYSTEM SET effective_cache_size = '512MB';"
        if ($LASTEXITCODE -ne 0) { throw "Could not apply the low-resource PostgreSQL profile." }
    }
} finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}
if ($newPostgresInstall) {
    Restart-Service -Name $PgService.Name -Force
    Start-Sleep -Seconds 3
}
$env:PGPASSWORD = $PgSuperPassword
try {
    $listenAddresses = (& $Psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -tAc "SHOW listen_addresses").Trim()
    if ($LASTEXITCODE -ne 0) { throw "Could not verify PostgreSQL network binding." }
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
if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip in the server virtual environment." }
& $VenvPython -m pip install --disable-pip-version-check -r (Join-Path $InstallRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Server Python dependencies could not be installed." }

$env:TEAM_ACTIVITY_ENV_FILE = $EnvFile
[Environment]::SetEnvironmentVariable("TEAM_ACTIVITY_ENV_FILE", $EnvFile, "Machine")
Push-Location $InstallRoot
try {
    & $VenvPython -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Database migrations failed." }

    # Bootstrap the owner whenever the account is absent, including after an interrupted install.
    $env:PGPASSWORD = $dbPassword
    try {
        $ownerExists = (& $Psql -h 127.0.0.1 -p 5432 -U team_activity_app -d team_activity -tAc "SELECT 1 FROM owner_account LIMIT 1").Trim()
        if ($LASTEXITCODE -ne 0) { throw "Could not check the dashboard owner account." }
    } finally {
        Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    }
    if ($ownerExists -ne "1") {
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
    sc.exe config TeamActivityMonitorServer depend= postgresql-x64-16 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not configure the server service to wait for PostgreSQL." }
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
$PowerShell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$RetentionScript = Join-Path $InstallRoot "windows\run-retention.ps1"
$RetentionAction = New-ScheduledTaskAction -Execute $PowerShell -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$RetentionScript`"" -WorkingDirectory $InstallRoot
$RetentionTrigger = New-ScheduledTaskTrigger -Daily -At 3:15AM
$SystemPrincipal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$TaskSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "TeamActivityMonitorRetention" -Action $RetentionAction -Trigger $RetentionTrigger -Principal $SystemPrincipal -Settings $TaskSettings -Force | Out-Null

$BackupScript = Join-Path $InstallRoot "windows\backup-postgres.ps1"
$BackupAction = New-ScheduledTaskAction -Execute $PowerShell -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$BackupScript`" -BackupDirectory `"$BackupDirectory`""
$BackupTrigger = New-ScheduledTaskTrigger -Daily -At 2:30AM
Register-ScheduledTask -TaskName "TeamActivityMonitorBackup" -Action $BackupAction -Trigger $BackupTrigger -Principal $SystemPrincipal -Settings $TaskSettings -Force | Out-Null

Write-Host ""
Write-Host "Team Activity Monitor server installed."
Write-Host "Local dashboard: http://127.0.0.1:8765/login"
Write-Host "Database: PostgreSQL 16 on loopback only; screenshots stored as BYTEA."
Write-Host "Backups: $BackupDirectory (use a separate physical drive for disaster recovery)."
Write-Host "For private remote access, install/sign in to Tailscale and run server\windows\configure-tailscale.ps1 as Administrator."
