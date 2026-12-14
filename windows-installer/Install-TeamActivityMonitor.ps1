$ErrorActionPreference = "Stop"
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $arguments -Wait
    exit
}

$PackageRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ServerInstaller = Join-Path $PackageRoot "server\windows\install-server.ps1"
$ClientInstaller = Join-Path $PackageRoot "client\installer\install.ps1"

Write-Host ""
Write-Host "TEAM ACTIVITY MONITOR - WINDOWS SETUP"
Write-Host "1. Install server on this PC"
Write-Host "2. Install client on this PC"
Write-Host "3. Install both server and client on this PC"
Write-Host ""
$choice = Read-Host "Choose 1, 2 or 3"
if ($choice -notin @("1", "2", "3")) { throw "Invalid installation choice." }

if ($choice -in @("1", "3")) {
    if (-not (Test-Path $ServerInstaller)) { throw "Server installer files are missing from this package." }
    & $ServerInstaller
    if ($LASTEXITCODE -ne 0) { throw "Server installation did not complete successfully." }

    $tailscale = Get-Command tailscale.exe -ErrorAction SilentlyContinue
    if ($tailscale) {
        $configure = Read-Host "Configure private Tailscale HTTPS access now? (Y/N)"
        if ($configure -match "^(Y|YES)$") {
            & (Join-Path $PackageRoot "server\windows\configure-tailscale.ps1")
        }
    } else {
        Write-Host "For remote access, install Tailscale on this server and your other devices, sign in to the same tailnet, then run server\windows\configure-tailscale.ps1."
    }
}

if ($choice -in @("2", "3")) {
    if (-not (Test-Path $ClientInstaller)) { throw "Client installer files are missing from this package." }
    & $ClientInstaller
    if ($LASTEXITCODE -ne 0) { throw "Client installation did not complete successfully." }
}

Write-Host ""
Write-Host "Setup process finished. Verify the server health page and device enrollment before relying on capture."
