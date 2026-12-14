# Run in an elevated PowerShell window. This removes services/tasks, not the database or backups.
$ErrorActionPreference = "Continue"
Stop-Service -Name "TeamActivityMonitorServer" -Force
$Python = Join-Path $env:ProgramFiles "TeamActivityMonitor\server\.venv\Scripts\python.exe"
$ServiceScript = Join-Path $env:ProgramFiles "TeamActivityMonitor\server\windows\service.py"
if ((Test-Path $Python) -and (Test-Path $ServiceScript)) {
    & $Python $ServiceScript remove
}
Unregister-ScheduledTask -TaskName "TeamActivityMonitorRetention" -Confirm:$false
Unregister-ScheduledTask -TaskName "TeamActivityMonitorBackup" -Confirm:$false
Remove-Item (Join-Path $env:ProgramFiles "TeamActivityMonitor\server") -Recurse -Force
Write-Host "Server application removed. PostgreSQL, the activity database, configuration and backups were preserved."
Write-Host "To remove data, first make and verify an external backup; then uninstall PostgreSQL separately."
