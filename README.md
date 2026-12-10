# Team Activity Monitor Cloud

A private, single-owner Work Activity System with an offline-first Windows desktop client, a lightweight Python cloud service, private S3-compatible image storage, and a password-protected dashboard.

## Approved first-release configuration

| Setting | Decision |
|---|---|
| Desktop OS | Windows 10/11 |
| Screenshot interval | 20 seconds |
| Capture mode | All monitors together, one composite screenshot per interval |
| Cloud retention | 90 days |
| Image storage | Private S3-compatible cloud storage |
| Dashboard access | One private owner account; no public registration |

## Architecture

1. **Windows service supervisor** — starts at boot, records boot and sign-in/sign-out events, supervises the interactive agent, and polls for authorized commands.
2. **Interactive capture agent** — starts at user sign-in, captures the virtual desktop every 20 seconds, generates thumbnails locally, and stores encrypted files plus queue metadata before attempting upload.
3. **Cloud API/dashboard** — FastAPI, PostgreSQL, Jinja2 server-rendered HTML, and private S3-compatible object storage.
4. **Remote management** — device-scoped commands for pause, resume, restart, stop capture, disable/enable, and device revocation. Signed update installation is not yet enabled.

The Windows service and capture agent are separate because Windows services cannot directly capture the logged-in user's interactive desktop.

## Current repository contents

- `server/`: FastAPI application, SQLAlchemy models, owner login, device enrollment, screenshot upload/finalize APIs, timeline/gallery/device dashboard, Alembic bootstrap, and retention script.
- `client/`: Windows capture agent, composite multi-monitor capture, DPAPI-protected local key, encrypted screenshot spool, SQLite queue, retry/backoff synchronization, system-tray controls, Windows service supervisor, and installer/uninstaller scripts.
- `deployment/`: Docker Compose, Caddy, environment template, S3 lifecycle policy, and systemd retention timer.
- `.github/workflows/ci.yml`: Python compile and server unit-test workflow.
- `docs/`: architecture, requirements, security, and phased implementation plan.

## Quick start — cloud

See [deployment/README.md](deployment/README.md). The deployment requires your own VPS, domain, and private S3-compatible bucket. No cloud credentials or production secrets are committed.

## Quick start — Windows client

See [client/README.md](client/README.md). Build and test on Windows 10/11. Create a one-time pairing token in the private dashboard, then run the elevated installer.

## Security and operational boundaries

- No public dashboard registration.
- Dashboard and screenshots require the single owner's authenticated session.
- S3 bucket must remain private; image access uses short-lived signed URLs.
- Local screenshot files are encrypted and are retained until the server confirms successful upload.
- The tray UI has no ordinary Exit item; the supervisor can restart an unexpectedly terminated agent.
- Local administrators retain standard Windows stop, disable, and uninstall controls. The application does not hide itself or interfere with Task Manager.
- The dashboard Stop Capture command stops capture but leaves the supervisor available for future remote commands.
- No keyboard logging, microphone, webcam, or arbitrary remote shell execution.

## Retention and capacity

Original screenshots, thumbnails, screenshot metadata, activity timeline events, and operational audit events have a 90-day cloud retention policy. S3 lifecycle rules expire image objects; the daily retention script removes matching database rows.

At 20-second intervals, a device creates 180 screenshots/hour. Actual storage depends on monitor count, resolution, desktop content, and lossless encoding. See [docs/implementation-plan.md](docs/implementation-plan.md) for capacity examples.

## Implementation status

**Initial MVP source and deployment scaffolding have been added on the feature branch.** This is not yet a production-verified release. The repository still requires CI results, Windows 10/11 VM testing, S3 provider compatibility testing, VPS deployment, backup/restore testing, and signed update implementation. The dashboard's Update Client command currently reports that signed updates are not configured; it does not execute arbitrary packages or commands.

Do not install this build on a primary workstation until the Windows installer and offline recovery tests have passed.
