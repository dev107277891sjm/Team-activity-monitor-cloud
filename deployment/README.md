# Local Windows Server Deployment (Primary)

The project no longer requires a VPS or S3-compatible storage. The intended deployment is a separate, always-on Windows 10 PC running the Python API and PostgreSQL 16 locally.

## Install

1. Download and extract the complete Windows release artifact.
2. On the dedicated server PC, double-click windows-installer\Install-TeamActivityMonitor.cmd.
3. Approve the Administrator prompt and choose Install server.
4. The installer provisions Python 3.12, PostgreSQL 16, the application database, owner account, Windows service, daily retention task, and daily backup task.
5. On the server PC, open http://127.0.0.1:8765/login to verify local access.

## Private remote access

1. Install Tailscale on the server PC and sign it into your tailnet.
2. Install Tailscale on each client/viewing device and sign those devices into the same tailnet.
3. Run server\windows\configure-tailscale.ps1 as Administrator on the server PC.
4. Run tailscale serve status and copy the private HTTPS URL.
5. Use that HTTPS URL when enrolling the desktop client and when opening the dashboard remotely.

Tailscale Serve keeps the dashboard within your tailnet and provides HTTPS. No router port forwarding or public DNS is needed. Do not enable Tailscale Funnel. PostgreSQL remains bound to the local machine and is never exposed to the network.

## Dashboard session security

The login cookie is Secure for HTTPS dashboard access through Tailscale Serve. Local login through http://127.0.0.1 works with a loopback-only cookie exception; the API itself remains inaccessible from other LAN devices.

## Server PC operating requirements

- Keep the PC powered on and prevent sleep while plugged in.
- Use a stable network connection and preferably wired Ethernet.
- Reserve a stable LAN address in the router if needed for local administration; the tailnet hostname is used for remote access.
- Keep Windows 10 22H2 updated and enrolled in eligible Extended Security Updates, or upgrade to Windows 11.
- Monitor free disk space. The database stores original screenshots and thumbnails as PostgreSQL BYTEA values.
- Configure a second physical disk or external target for database backups, and enable BitLocker on both volumes. The installer uses D: if available; otherwise backups are on the system disk and do not protect against disk failure.

## Retention and backups

A Windows Scheduled Task runs server/windows/run-retention.ps1 daily as SYSTEM; the wrapper explicitly loads the protected ProgramData environment file before invoking server/scripts/run_retention.py. Missed runs start when Windows becomes available. It deletes screenshots, timeline events, commands, and operational audit records older than 90 days.

A second scheduled task runs server/windows/backup-postgres.ps1 daily and retains a 3-day rolling set of compressed PostgreSQL backups. Each dump is validated before being moved into the backup set, and missed runs start when Windows becomes available. Backups contain screenshot bytes and may be large. The backup retention window is separate from the 90-day live-data retention policy.

## Uninstall

Run server\windows\uninstall-server.ps1 as Administrator. It removes the API service and scheduled tasks but deliberately preserves PostgreSQL, the activity database, environment file, and backups. Back up and verify the data before separately uninstalling PostgreSQL.
