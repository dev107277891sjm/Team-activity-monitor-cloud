# Team Activity Monitor Cloud

A personal, offline-first work activity system with a Windows desktop client, a lightweight Python cloud service, and a password-protected web dashboard.

> **Project status:** Architecture and requirements baseline. This commit records the approved direction; application code has not been implemented yet.

## Goals

- Capture desktop screenshots at a configurable interval (20 seconds by default).
- Keep capturing while the PC is offline by writing screenshots and metadata to an encrypted local queue.
- Synchronize queued screenshots safely after connectivity returns.
- Browse screenshots by date, time, and device from an authenticated web dashboard.
- Record system boot, user sign-in, client lifecycle, network, and capture events on a unified timeline.
- Start the Windows background service at system boot and the interactive capture agent when the user signs in.
- Provide remote pause, resume, restart, update, disable, enable, and device-revocation controls.
- Keep server CPU and RAM usage low by avoiding unnecessary workers, image processing, and frontend infrastructure.

## Architecture at a glance

1. **Windows service supervisor** — starts with Windows, manages the interactive agent, records boot/session events, checks for commands, and recovers the agent after unexpected failures.
2. **Per-user desktop capture agent** — runs in the logged-in desktop session, captures screenshots, creates thumbnails, writes to SQLite plus an encrypted local spool, and uploads when online.
3. **Python cloud API and dashboard** — FastAPI, PostgreSQL, server-rendered HTML/HTMX, and S3-compatible object storage.
4. **Remote management plane** — authenticated, audited, expiring commands delivered to authorized devices.

The Windows service and interactive capture agent are separate because Windows services cannot directly capture the signed-in user's desktop session.

## Important control and safety boundary

The client will not offer an ordinary Exit command in its tray UI. A service supervisor can restart the capture agent after an unexpected crash or process termination. The application will remain visible and documented, and the local Windows administrator must retain the ability to stop, disable, or uninstall it. The design will not hide the process, defeat Task Manager, or make the software impossible for an authorized administrator to control.

A dashboard **Stop Client** command stops screenshot capture and the interactive agent while leaving the small management service available to receive future commands. A full service shutdown cannot receive remote commands until the service is started again.

## Documentation

- [System architecture](docs/architecture.md)
- [Product requirements and acceptance criteria](docs/requirements.md)
- [Security, operations, and resource budget](docs/security-and-operations.md)

## Initial implementation direction

- Desktop: Python, PySide6, MSS, Pillow, SQLite, HTTPX, Windows Service Control Manager integration, Windows Credential Manager / DPAPI.
- Server: Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Jinja2, HTMX.
- Image storage: S3-compatible object storage; PostgreSQL stores metadata, not image binaries.
- Deployment: Docker Compose and Caddy on a small Ubuntu VPS.
- Initial desktop target: Windows 10/11. Other operating systems can be added after the Windows MVP.

## Current implementation status

No production code, installer, cloud deployment, credentials, or secrets are included in this architecture-only baseline. The next step is to confirm the remaining product choices and implement the server API/database foundation, followed by the Windows client.
