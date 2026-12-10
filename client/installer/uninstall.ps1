# Run from an elevated PowerShell prompt.
$ErrorActionPreference = "Continue"
sc.exe stop TeamActivityMonitor | Out-Null
Stop-ScheduledTask -TaskName "TeamActivityMonitorAgent" -ErrorAction SilentlyContinue
Stop-ScheduledTask -TaskName "TeamActivityMonitorTray" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "TeamActivityMonitorAgent" -Confirm:$false
Unregister-ScheduledTask -TaskName "TeamActivityMonitorTray" -Confirm:$false
& (Join-Path $env:ProgramFiles "TeamActivityMonitor\TeamActivityService.exe") remove
Remove-Item (Join-Path $env:ProgramFiles "TeamActivityMonitor") -Recurse -Force
Write-Host "Application binaries and startup registrations removed. Local queued data was preserved in ProgramData."
Write-Host "After verifying synchronization, remove the ProgramData\TeamActivityMonitor folder separately if desired."
