# Windows-hosted Server

## Production target

The server runs on a separate always-on Windows 10 PC. It is a Python/FastAPI application installed as a Windows service and backed by PostgreSQL 16.

- FastAPI + Uvicorn, one worker.
- PostgreSQL 16 running as a local Windows service.
- Server listens on 127.0.0.1:8765 only.
- Tailscale Serve provides private HTTPS access to the dashboard/API.
- Original composite screenshots and thumbnails are stored in PostgreSQL BYTEA columns.
- No VPS, S3 bucket, Docker Desktop, or public database port is required.

## One-click install

Use the complete Windows release ZIP and run windows-installer\Install-TeamActivityMonitor.cmd. Select Server on the dedicated Windows 10 PC.

The installer:
1. Installs machine-wide Python 3.12 and PostgreSQL 16 using Windows Package Manager when absent; the server service runs as LocalSystem.

2. Creates a dedicated PostgreSQL application role and database.
3. Creates a protected server environment file under ProgramData.
4. Creates a Python virtual environment and installs server dependencies.
5. Applies Alembic migrations.
6. Prompts for the single dashboard owner email and password.
7. Registers the FastAPI process as an automatic Windows service.
8. Schedules daily 90-day retention cleanup and daily database backups.

Run the installer from an Administrator account. The installer preserves an existing Team Activity Monitor database and refuses to overwrite an unrecognized database role.

## Manual development setup

Python 3.12 is recommended. For local development, SQLite may be used for tests only; production should use PostgreSQL.

PowerShell:

    cd server
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt

    $env:DATABASE_URL = "postgresql+asyncpg://team_activity_app:password@127.0.0.1:5432/team_activity"
    python -m alembic upgrade head
    python scripts/bootstrap_owner.py --email you@example.com
    uvicorn app.main:app --host 127.0.0.1 --port 8765

For a non-default environment file, set TEAM_ACTIVITY_ENV_FILE before importing the application.

## Screenshot storage

The screenshots table stores:
- image_data BYTEA: original compressed composite screenshot.
- thumbnail_data BYTEA: gallery thumbnail.
- SHA-256 checksums, content types, sizes, dimensions, capture timestamp, and monitor layout.

The client sends the original and thumbnail through authenticated API endpoints. The server checks expected size and SHA-256 before storing the binary payload. Gallery and timeline metadata queries select only metadata columns, so they do not load screenshot blobs into memory. Image requests load only the requested original or thumbnail and require the owner's authenticated session.

## Windows service and operations

- Service script: windows/service.py.
- Install script: windows/install-server.ps1.
- Uninstall script: windows/uninstall-server.ps1 (preserves PostgreSQL data).
- Retention: windows/run-retention.ps1 invokes scripts/run_retention.py as a daily SYSTEM task; missed runs start when Windows becomes available.
- Backup: windows/backup-postgres.ps1, scheduled daily with a rolling retention window. Dumps are written to a temporary file, validated with pg_restore, then atomically moved into the backup set.

The app service binds to loopback and is configured to start after the PostgreSQL Windows service. PostgreSQL is local only. Do not open TCP 5432 or 8765 on the router/firewall for public access.

## Remote dashboard

Install and sign in to Tailscale on the server PC and each device that needs access. Run windows/configure-tailscale.ps1 as Administrator on the server. It runs:

    tailscale serve --bg 8765
    tailscale serve status

Use the HTTPS hostname printed by Tailscale Serve as the API/dashboard URL when enrolling remote clients. Tailscale Serve is private to your tailnet and requires HTTPS certificates enabled for that tailnet. Do not use Tailscale Funnel.

## Backups and disk

The database includes screenshot bytes. Backups can therefore be large. The default scheduled backup retention is 3 days. The installer uses D:\TeamActivityMonitorBackups when D: exists; otherwise it uses ProgramData on the system disk. Configure a separate physical disk or external backup destination before production use, and enable BitLocker on both server and backup volumes. Test restore procedures.

PostgreSQL deletes expired screenshot rows after 90 days. Disk space may not shrink immediately because PostgreSQL reuses freed pages through vacuum/autovacuum. Monitor free disk space and database size.

## Session cookies

The owner login sets the Secure cookie attribute for HTTPS requests (including the Tailscale Serve URL). For the server PC's loopback-only http://127.0.0.1 address, the Secure attribute is omitted so local login works; the API remains bound to loopback and is not exposed to the LAN.

## Health checks

- http://127.0.0.1:8765/healthz: process liveness.
- http://127.0.0.1:8765/readyz: database readiness.
- http://127.0.0.1:8765/login: private dashboard login.

The server PC must stay powered on and awake. Use a stable power supply/UPS where possible and configure Windows to sleep never while plugged in.
