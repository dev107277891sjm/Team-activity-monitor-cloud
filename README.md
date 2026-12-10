# Team Activity Monitor Cloud

A private, single-owner Work Activity System with an offline-first Windows desktop client, a lightweight Python cloud service, private S3-compatible image storage, and a password-protected dashboard.

> **Project status:** Approved architecture and implementation plan. No application code or production deployment has been created yet.

## Approved first-release configuration

| Setting | Decision |
|---|---|
| Desktop OS | Windows 10/11 |
| Screenshot interval | 20 seconds |
| Capture mode | All monitors together, one composite screenshot per interval |
| Cloud retention | 90 days for screenshots, thumbnails, screenshot metadata, and activity timeline events |
| Image storage | Private S3-compatible cloud storage |
| Dashboard access | One private owner account; no public registration or additional users |

## Goals

- Capture the complete virtual desktop as one composite image every 20 seconds while the user is signed in and the workstation is unlocked.
- Preserve monitor layout, resolution, and display-position metadata.
- Keep capture working offline using an encrypted local queue.
- Synchronize queued screenshots safely after connectivity returns.
- Browse screenshots and system activity by date and time in a private dashboard.
- Record boot/reboot, sign-in, lock/unlock, client lifecycle, network, and capture events on one timeline.
- Start a Windows background service at boot and the interactive capture agent at user sign-in.
- Provide authorized remote pause, resume, restart, update, disable, enable, and device-revocation controls.
- Keep server CPU and RAM use low by moving image encoding and thumbnail generation to the desktop client.

## Architecture at a glance

1. **Windows service supervisor** — starts with Windows, records boot/session events, manages the interactive agent, checks for authorized commands, and recovers the agent after unexpected failure.
2. **Per-user desktop capture agent** — runs in the logged-in desktop session, captures all monitors into one composite image, creates thumbnails, writes to SQLite plus an encrypted local spool, and uploads when online.
3. **Python cloud API and private dashboard** — FastAPI, PostgreSQL, server-rendered HTML/HTMX, and S3-compatible object storage.
4. **Remote management plane** — authenticated, audited, expiring, device-scoped commands and signed client updates.

The Windows service and interactive capture agent are separate because Windows services cannot directly capture the signed-in user's desktop session.

## Retention and storage

- Original composite screenshots, thumbnails, screenshot metadata, and activity timeline events have a 90-day cloud retention period.
- S3-compatible lifecycle rules expire original and thumbnail objects after 90 days.
- A daily lightweight maintenance job removes corresponding expired database records.
- Local queued images are never removed before successful cloud acknowledgement.
- Storage capacity must be measured using representative multi-monitor captures before production sizing.

## Important control and safety boundary

The tray UI will not offer an ordinary Exit command. The supervisor can restart the capture agent after unexpected termination. The application remains visible and documented, and the local Windows administrator retains standard stop, disable, and uninstall controls. The design will not hide the process, defeat Task Manager, or prevent an authorized administrator from controlling the software.

A dashboard **Stop Capture** command stops screenshot capture and the interactive agent while leaving the small management service available for future commands. A full service shutdown cannot receive remote commands until the service is started again.

## Documentation

- [System architecture](docs/architecture.md)
- [Product requirements and acceptance criteria](docs/requirements.md)
- [Security, operations, and resource budget](docs/security-and-operations.md)
- [Phased implementation plan and storage capacity model](docs/implementation-plan.md)

## Technology direction

- Desktop: Python, PySide6, MSS, Pillow, SQLite, HTTPX, Windows Service Control Manager integration, Windows Credential Manager / DPAPI.
- Server: Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Jinja2, HTMX.
- Images: lossless WebP originals where supported, PNG fallback, locally generated WebP thumbnails.
- Storage: private S3-compatible object storage; PostgreSQL stores metadata, not image binaries.
- Deployment: Docker Compose and Caddy on a small Ubuntu VPS.
- Initial desktop target: Windows 10/11. Other operating systems are out of scope for the first release.

## Current implementation status

Architecture and planning only. No production code, installer, live cloud deployment, storage bucket, credentials, or secrets have been created. Implementation will follow the phases in [docs/implementation-plan.md](docs/implementation-plan.md).
