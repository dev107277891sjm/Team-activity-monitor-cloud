# Team Activity Monitor

A private, single-owner work activity system with a Windows desktop capture client, a Windows-hosted Python server, PostgreSQL screenshot storage, and a password-protected web dashboard.

## Target deployment

The primary deployment is a separate always-on Windows 10 PC in your home or office. No VPS is required.

- Server PC: Windows 10, Python 3.12, FastAPI Windows service, PostgreSQL 16.
- Client PC: Windows 10/11, interactive screenshot agent and local encrypted offline queue.
- Remote access: Tailscale Serve provides private HTTPS access to the dashboard and API. Install Tailscale on the server and each client/viewing device, and sign them into the same tailnet.
- Database: PostgreSQL on the server PC. Original screenshots and thumbnails are stored as binary BYTEA columns in PostgreSQL; no S3 bucket is required.
- Capture: One composite image of all monitors every 20 seconds.
- Retention: 90 days for screenshots, thumbnails, screenshot metadata, timeline events, and operational audit records.
- Accounts: One private owner account; no public registration.

## Architecture

1. Windows server service starts at boot and serves the FastAPI dashboard/API on 127.0.0.1:8765, connecting to local PostgreSQL. It uses one Uvicorn worker and a small database pool.
2. PostgreSQL 16 stores owner/device records, timeline events, commands, audit history, screenshot metadata, original image BYTEA, and thumbnail BYTEA.
3. Tailscale Serve proxies private tailnet HTTPS requests to the loopback-only application. PostgreSQL is never exposed to the LAN or public internet.
4. Windows capture client starts at user sign-in, captures all monitors, writes encrypted files to a local SQLite-backed queue, and retries uploads after network recovery.
5. Private dashboard provides login, overview, screenshot gallery, timeline, device enrollment, and remote capture controls.

## One-package Windows installer

Download and extract the complete Windows release artifact, then double-click:

windows-installer\Install-TeamActivityMonitor.cmd

Choose Server, Client, or Both. The server installer provisions Python 3.12, PostgreSQL 16, the database, owner account, Windows service, daily retention cleanup, and daily database backups. The client installer registers capture-agent and tray startup tasks.

See windows-installer/README.md for the two-PC setup.

## Remote access and network security

- The application binds to loopback only (127.0.0.1:8765).
- PostgreSQL listens locally and is not exposed to other devices.
- Tailscale Serve provides an HTTPS URL available only within your tailnet.
- Install Tailscale on the server, client, and any device used to view the dashboard remotely.
- Do not configure router port forwarding, expose port 5432, or enable Tailscale Funnel.
- The server PC must remain powered on and awake for remote access.

## Repository layout

- server/: FastAPI application, PostgreSQL models, BYTEA upload/retrieval API, Alembic migrations, Windows service and installer scripts, backup and retention jobs.
- client/: Windows capture agent, composite multi-monitor capture, DPAPI-protected local key, encrypted screenshot spool, SQLite queue, retry/backoff, tray, Windows service supervisor, and client installer.
- windows-installer/: one-package role selector and Windows launcher.
- docs/: architecture, requirements, security, operations, and implementation status.
- .github/workflows/: Linux CI and Windows client/release package build.

## Storage planning

A 20-second interval creates 180 screenshots per hour: 129,600 screenshots at 8 capture hours/day over 90 days, or 388,800 at 24-hour capture. At an illustrative 500 KB per original image, original images alone require about 64.8 GB or 194.4 GB respectively. Thumbnails, PostgreSQL overhead, WAL, and backups require additional space. Measure actual captures and keep substantial free disk space.

Database backups contain screenshot binaries too. The default backup folder uses D: when available; otherwise it uses ProgramData on the same disk. A second physical disk or external backup target is strongly recommended.

## Security and limitations

- Screenshots are served only after owner authentication and are marked private/no-store.
- Uploads are authenticated per device and checked against declared size and SHA-256.
- The local queue remains encrypted until the server acknowledges successful storage.
- The client is visible and does not block Task Manager or local administrator controls.
- No keylogging, microphone, webcam, or arbitrary remote shell execution.
- Signed client self-update is not enabled until package signing and rollback are implemented.

## Windows 10 support

Windows 10 standard support ended on 14 October 2025. Use Windows 10 22H2 with eligible Extended Security Updates, or preferably upgrade the server PC to Windows 11 when possible. See Microsoft's Windows 10 ESU information: https://www.microsoft.com/en-gb/windows/extended-security-updates

## Status

The repository is being adapted for the local Windows server architecture. This branch includes the database-backed screenshot API and Windows installation scaffolding. CI, Windows 10 VM installation tests, backup/restore testing, and end-to-end Tailscale connectivity testing are required before production use.
