# Product Requirements and Acceptance Criteria — Local Windows Server

## 1. Scope and approved configuration

The first release is a private, single-owner Work Activity System. A dedicated Windows 10 PC hosts the server and database. One or more Windows 10/11 client PCs capture their own interactive desktops and synchronize to that server.

| Setting | Approved value |
|---|---|
| Server OS | Windows 10 22H2 (Windows 11 preferred) |
| Client OS | Windows 10/11 |
| Screenshot interval | 20 seconds |
| Capture mode | All monitors together as one composite image |
| Live retention | 90 days |
| Screenshot storage | PostgreSQL BYTEA |
| Database | PostgreSQL 16 on local server PC |
| API/dashboard | Python 3.12 + FastAPI |
| Remote access | Private Tailscale Serve HTTPS |
| Dashboard access | One private owner account |

No VPS, S3-compatible bucket, public dashboard registration, or public database endpoint is required for the primary deployment.

## 2. Server requirements

- Run the Python FastAPI application as a Windows service with automatic startup and recovery.
- Run PostgreSQL 16 as a Windows service, listening on loopback only.
- Bind the API to 127.0.0.1:8765 by default.
- Use one Uvicorn worker and a small bounded database connection pool.
- Store original screenshots and thumbnails in PostgreSQL BYTEA columns.
- Store database credentials and app secrets in an ACL-restricted ProgramData environment file.
- Install Python 3.12 and PostgreSQL 16 automatically when absent, using Windows Package Manager.
- Create a dedicated application database role; do not run the application as postgres superuser.
- Create a single owner account through the installer/CLI.
- Run 90-day retention cleanup and database backup as scheduled Windows tasks.
- Rotate server logs and expose liveness/readiness endpoints.
- Do not require Docker Desktop, WSL2, a VPS, or an S3 bucket.

## 3. Network and remote access requirements

- Remote access is private to the owner's Tailscale tailnet.
- Tailscale Serve proxies HTTPS requests to the loopback API.
- The server and every remote client/viewing device must be signed into the same tailnet.
- Do not expose PostgreSQL to LAN or public internet.
- Do not configure router port forwarding or Tailscale Funnel.
- If the server PC or internet connection is unavailable, remote dashboard access is unavailable; clients continue local offline queuing.
- The owner can use localhost on the server PC for local administration.

## 4. Desktop client requirements

### Capture

- Capture one composite image of the complete Windows virtual desktop every 20 seconds.
- Include all connected monitors in one screenshot record per interval.
- Preserve monitor geometry and handle mixed resolutions, portrait displays, negative coordinates, and gaps in the virtual desktop.
- Preserve original capture timestamps in UTC.
- Store screenshot UUID, checksum, dimensions, byte size, and monitor-layout metadata.
- Generate a smaller thumbnail locally.
- Capture only while the user is signed in and the workstation is unlocked.
- Pause capture when Windows is locked or the user signs out.
- Provide a visible capture indicator and local pause control.
- Do not collect keyboard input, microphone, webcam, credentials, or unrelated sensor data.

### Offline-first storage

- Persist the image locally before network activity.
- Use SQLite for the durable queue and an encrypted local spool for image files.
- Continue capture during internet loss while signed in and unlocked.
- Retry upload with bounded exponential backoff.
- Resume pending uploads after agent crash, service restart, or Windows reboot.
- Upload oldest pending items first.
- Use stable screenshot UUIDs and idempotent server writes.
- Delete a local image only after server confirmation.
- Warn and pause safely when local storage quota is reached; never silently discard pending screenshots.

### Startup and lifecycle

- Install a Windows service configured for automatic startup at boot.
- Start the interactive capture agent after user sign-in using a standard per-user task/session mechanism.
- The service supervises the interactive agent and records boot/session events.
- Restart the agent after unexpected failure using standard service-supervisor recovery.
- Keep the client visible and documented; do not hide it or interfere with Task Manager.
- The local Windows administrator retains an emergency stop, disable, and uninstall path.

## 5. Screenshot storage API

- The client prepares a screenshot record with UUID, capture time, sizes, image types, dimensions, monitor layout, and SHA-256 hashes.
- The server creates a pending screenshot row and returns upload endpoints.
- The client uploads original and thumbnail bytes through device-authenticated PUT endpoints.
- The server enforces maximum size, exact byte length, supported MIME type, and SHA-256.
- The server stores original and thumbnail bytes in separate BYTEA columns.
- Finalize marks a screenshot available only when both binary values exist and match expected sizes.
- Image retrieval requires the owner's authenticated session.
- Gallery/timeline queries must not select or load image binary columns.
- Manual deletion and 90-day retention remove both binary values with their metadata.

## 6. Timeline requirements

The timeline includes system boot, user sign-in/sign-out, workstation lock/unlock, service start, capture-agent lifecycle, network offline/online, screenshot captured/uploaded, client updates, remote commands, and device revocation.

Every event stores occurred_at and received_at. The UI orders by occurred_at. Events created offline appear at their original time after synchronization.

A boot event is generated by comparing the current Windows boot-session identifier/boot time with the last locally stored identifier. A shutdown event is best effort only.

## 7. Dashboard and account requirements

- One owner account only; no public registration.
- Argon2id password hashing, secure session cookies, CSRF protection, login rate limiting, and session expiration.
- Short-lived single-use device pairing tokens and per-device credentials.
- Overview with device status, recent events, screenshot count, pending sync, and storage status.
- Timeline with system-event markers and UTC date filters.
- Screenshot gallery with date filters, lazy-loaded thumbnails, and full-resolution viewer.
- Device management with enrollment, capture controls, revocation, and command history.
- Manual screenshot deletion and audit record.
- All screenshot responses require owner authentication and use private/no-store cache headers.

## 8. Retention and backup requirements

- Live screenshots, thumbnails, screenshot metadata, timeline events, commands, and operational audit records: 90 days.
- Run daily Windows scheduled retention cleanup.
- Use PostgreSQL autovacuum to reclaim deleted storage pages for reuse.
- Back up the database daily in PostgreSQL custom format.
- Retain a short rolling set of backups; configure an external/separate physical backup drive.
- Backups contain screenshot BYTEA data and can be large.
- Backup retention is separate from live 90-day retention.
- Test restore before relying on the server.

## 9. Installation requirements

The combined Windows package offers Server, Client, or Both installation modes.

Server mode installs Python 3.12, PostgreSQL 16, database role/database, environment file, migrations, owner account, Windows service, retention task, and backup task.

Client mode installs the capture agent, service supervisor, tray, encrypted spool and SQLite queue, enrollment, and automatic startup tasks.

## 10. Acceptance tests

1. Install server on a clean Windows 10 22H2 VM.
2. Verify PostgreSQL and API start automatically after reboot.
3. Verify API listens only on 127.0.0.1 and PostgreSQL is not exposed to LAN.
4. Install client on a separate Windows 10/11 VM and enroll via Tailscale HTTPS.
5. Capture all monitors as one composite screenshot every 20 seconds.
6. Verify mixed monitor resolutions, portrait displays, negative coordinates, and virtual desktop gaps.
7. Lock Windows: capture pauses and a lock event is recorded.
8. Unlock Windows: capture resumes according to policy.
9. Disconnect network for at least 30 minutes: screenshots continue to queue locally.
10. Restore network: queued screenshots upload oldest-first without duplicates.
11. Interrupt upload: retry completes and checksum validation succeeds.
12. Reboot client while offline: boot and sign-in events synchronize later with original timestamps.
13. Terminate capture agent unexpectedly: supervisor restarts it.
14. Fill local spool to quota: client warns and pauses without deleting pending data.
15. Pause capture remotely: existing queued uploads can finish, but new captures are rejected.
16. Attempt unauthenticated screenshot download: access is denied.
17. Verify gallery and timeline metadata queries do not load BYTEA fields.
18. Verify 90-day cleanup removes old screenshot binary data and related records.
19. Restore a database backup onto a test PostgreSQL instance and verify screenshots can be viewed.
20. Verify local administrators can stop/uninstall software using standard Windows controls.

## 11. Out of scope

- VPS or public cloud hosting for the primary deployment.
- S3-compatible screenshot storage.
- Multi-user organizations and public registration.
- Hidden monitoring or preventing authorized administrator control.
- Keylogging, audio recording, webcam recording, or credential capture.
- OCR, AI activity classification, productivity scoring, or application analytics.
- Arbitrary remote shell execution.
- Native mobile applications.
- High-availability clusters.
