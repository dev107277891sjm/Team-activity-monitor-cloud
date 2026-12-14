$ErrorActionPreference = "Stop"
$tailscale = Get-Command tailscale.exe -ErrorAction SilentlyContinue
if (-not $tailscale) {
    throw "Tailscale is not installed. Install it on the server PC and every device that needs private remote access, then sign all devices into the same tailnet."
}
$status = & tailscale status 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Tailscale is installed but not connected. Sign in to Tailscale first, then rerun this script."
}
& tailscale serve --bg 8765
if ($LASTEXITCODE -ne 0) {
    throw "Tailscale Serve could not be enabled. Check that HTTPS certificates are enabled for your tailnet."
}
Write-Host ""
Write-Host "Private dashboard proxy configured."
Write-Host "Run 'tailscale serve status' to see the HTTPS URL for this server."
Write-Host "Install Tailscale and sign in on each remote client before opening that URL."
Write-Host "Do not enable Tailscale Funnel or configure router port forwarding for this private dashboard."
