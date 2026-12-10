# Run from an elevated PowerShell prompt.
$ErrorActionPreference = "Continue"
sc.exe stop TeamActivityMonitor | Out-Null
& (Join-Path $env:ProgramFiles "TeamActivityMonitor\TeamActivityService.exe") remove
Unregister-ScheduledTask -TaskName "TeamActivityMonitorAgent" -Confirm:$false
Unregister-ScheduledTask -TaskName "TeamActivityMonitorTray" -Confirm:$false
Remove-Item (Join-Path $env:ProgramFiles "TeamActivityMonitor") -Recurse -Force
Write-Host "Application binaries and startup registrations removed. Local queued data was preserved in ProgramData."
Write-Host "After verifying synchronization, remove the ProgramData\TeamActivityMonitor folder separately if desired."
