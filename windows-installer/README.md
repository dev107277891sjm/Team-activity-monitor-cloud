# Windows one-package installer

The Windows release ZIP contains the server, client executables, and a role-selecting PowerShell installer.

1. Download and extract the complete release ZIP.
2. Double-click `windows-installer\Install-TeamActivityMonitor.cmd`.
3. Approve the Windows administrator prompt.
4. Choose **Server**, **Client**, or **Both**.
5. For a server PC, the installer provisions machine-wide Python 3.12, PostgreSQL 16, the database, the owner account, the Windows server service (dependent on PostgreSQL), daily retention, and daily database backups.
6. For a client PC, the installer enrolls the device using a one-time pairing token from the dashboard.

For your intended two-PC setup:
- Run **Server** on the dedicated Windows 10 PC.
- Install and sign in to Tailscale on the server and each client/viewing device.
- Run `server\windows\configure-tailscale.ps1` as Administrator on the server. It configures Tailscale Serve to provide a private HTTPS dashboard URL.
- On the everyday PC, run **Client** and enter the Tailscale HTTPS URL, not the server's loopback address.
- Create a one-time pairing token in Dashboard > Devices and enter it during client enrollment.

The application server binds to 127.0.0.1 only. PostgreSQL also remains local to the server PC. No router port forwarding or public database exposure is required. Do not enable Tailscale Funnel for this private dashboard. Dashboard session cookies use the Secure attribute over Tailscale HTTPS; local access through http://127.0.0.1 is supported as a loopback-only exception.

The daily maintenance tasks are configured to run after a missed schedule when Windows becomes available. The installer does not configure Windows power settings. Set the server PC to remain awake while plugged in, and configure a DHCP reservation so the server remains stable on the local network. Tailscale remote access also requires the server PC and client PC to be powered on and connected.

Backups default to a second drive (D:) when present; otherwise they are stored under ProgramData on the same drive. Configure an external or separate physical drive before production use.
