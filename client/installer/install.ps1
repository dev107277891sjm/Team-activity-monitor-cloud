$ErrorActionPreference = "Stop"
$InstallDir = Join-Path $env:ProgramFiles "TeamActivityMonitor"
$DataDir = Join-Path $env:ProgramData "TeamActivityMonitor"
$SourceDir = Join-Path $PSScriptRoot "..\dist"

New-Item -ItemType Directory -Force -Path $InstallDir, $DataDir | Out-Null
Copy-Item (Join-Path $SourceDir "TeamActivityAgent.exe") $InstallDir -Force
Copy-Item (Join-Path $SourceDir "TeamActivityService.exe") $InstallDir -Force
Copy-Item (Join-Path $SourceDir "TeamActivityEnroll.exe") $InstallDir -Force

# Keep the shared queue readable only by SYSTEM, Administrators, and this user.
icacls $DataDir /inheritance:r | Out-Null
icacls $DataDir /grant:r "SYSTEM:(OI)(CI)F" "BUILTIN\Administrators:(OI)(CI)F" "$($env:USERDOMAIN)\$($env:USERNAME):(OI)(CI)M" | Out-Null

Write-Host "Create a one-time pairing token in Dashboard > Devices."
& (Join-Path $InstallDir "TeamActivityEnroll.exe")
if ($LASTEXITCODE -ne 0) { throw "Device enrollment failed." }

$Agent = Join-Path $InstallDir "TeamActivityAgent.exe"
$Service = Join-Path $InstallDir "TeamActivityService.exe"
$UserId = "$($env:USERDOMAIN)\$($env:USERNAME)"
$Principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $UserId

$AgentAction = New-ScheduledTaskAction -Execute $Agent -Argument "--run-agent"
Register-ScheduledTask -TaskName "TeamActivityMonitorAgent" -Action $AgentAction -Trigger $Trigger -Principal $Principal -Force | Out-Null
$TrayAction = New-ScheduledTaskAction -Execute $Agent -Argument "--tray"
Register-ScheduledTask -TaskName "TeamActivityMonitorTray" -Action $TrayAction -Trigger $Trigger -Principal $Principal -Force | Out-Null

& $Service --startup auto install
if ($LASTEXITCODE -ne 0) { throw "Could not install Windows supervisor service." }
sc.exe failure TeamActivityMonitor reset= 86400 actions= restart/5000/restart/15000/restart/60000 | Out-Null
sc.exe start TeamActivityMonitor | Out-Null
Start-ScheduledTask -TaskName "TeamActivityMonitorAgent"
Start-ScheduledTask -TaskName "TeamActivityMonitorTray"

Write-Host "Installed. The visible agent starts at user sign-in; the supervisor starts at boot."
