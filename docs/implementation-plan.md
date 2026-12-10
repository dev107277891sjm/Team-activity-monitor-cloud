# Implementation Plan and Delivery Status

## 1. Approved baseline

| Setting | Decision |
|---|---|
| Desktop OS | Windows 10/11 |
| Capture interval | 20 seconds |
| Capture mode | All monitors together, one composite image per interval |
| Cloud retention | 90 days |
| Image storage | Private S3-compatible object storage |
| Dashboard access | One private owner account |

## 2. Delivery status

The initial MVP source has been added to the feature branch. Source creation is not the same as successful runtime validation; CI, Windows VM testing, S3 integration testing, and production deployment remain required.

| Phase | Status | Notes |
|---|---|---|
| 0. Architecture | Complete | Approved configuration and specifications committed. |
| 1. Cloud foundation | Implemented, unverified | FastAPI, SQLAlchemy models, Alembic bootstrap, Docker Compose, Caddy, health endpoints. |
| 2. Private owner/device identity | Implemented, unverified | One-owner bootstrap CLI, Argon2id password hashing, DB-backed sessions, login throttling, device pairing tokens and revocation. |
| 3. Screenshot storage | Implemented, unverified | Presigned S3 upload, finalize checks for sizes and checksum metadata, authenticated image URLs, 90-day lifecycle/DB cleanup. |
| 4. Dashboard | Initial implementation | Login, overview, timeline, gallery, UTC date filters, screenshot deletion, device enrollment, device presence and command history. UX refinements and full end-to-end validation remain. |
| 5. Windows client | Initial implementation | Composite capture, local encrypted spool, SQLite queue, retry/backoff, tray, boot supervisor and logon tasks. Requires Windows 10/11 VM testing and installer hardening. |
| 6. Remote management/update | Partial | Pause/resume/restart/stop/disable/enable/revoke commands are scaffolded. Signed update manifest, package verification and rollback are not implemented. |
| 7. Production readiness | Not started | VPS deployment, S3 provider verification, backup/restore, security review, resource benchmarks and acceptance testing remain. |

## 3. Implemented cloud features

- FastAPI application and health/readiness endpoints.
- SQLAlchemy models for owner, web sessions, devices, pairing tokens, screenshots, events, commands, and audit history.
- Alembic initial schema bootstrap.
- One-owner bootstrap command; no public registration route.
- Argon2id password hashing, DB-backed session tokens, CSRF validation on dashboard actions, and in-process login throttling for the single-worker deployment.
- Device enrollment with single-use 10-minute pairing token and hashed device credentials.
- Device heartbeat, event batch ingestion, command polling/acknowledgement.
- S3 presigned upload/download URLs.
- Finalize checks for original/thumbnail size and S3 SHA-256 metadata.
- Private dashboard pages for overview, timeline, gallery, and devices; UTC date filtering, screenshot deletion, device presence and recent command history.
- 90-day S3 lifecycle policy and daily database cleanup script.

## 4. Implemented Windows client features

- MSS virtual-desktop capture for all monitors as one composite image.
- Lossless WebP original with PNG fallback; locally generated WebP thumbnail with PNG fallback.
- Monitor geometry metadata.
- DPAPI machine-protected Fernet key and encrypted screenshot spool.
- SQLite queue with retry scheduling and interrupted-upload recovery.
- Capture and network synchronization in separate threads so slow uploads do not block the capture loop.
- Oldest-first direct-to-S3 upload and server finalize.
- Local pause/resume tray controls.
- Windows service supervisor configured for automatic startup and agent recovery.
- Per-user scheduled tasks to start the capture agent and tray after sign-in.
- Boot and console sign-in/sign-out event recording.
- Local administrator stop/uninstall path retained.

## 5. Remaining work before a safe release

1. Run CI and resolve all failures.
2. Add and test a Windows 10/11 build pipeline or provide a reproducible local build.
3. Validate PyInstaller service registration, scheduled-task identity, DPAPI behavior, tray startup, and lock/unlock detection on a clean Windows VM.
4. Test mixed monitor resolutions, DPI scales, portrait monitors, negative coordinates, and virtual desktop gaps.
5. Test 30-minute offline capture, interrupted uploads, duplicate finalize requests, application crash, reboot while offline, and local spool quota behavior.
6. Test S3 presigned PUT and HEAD metadata behavior against the selected provider.
7. Add dashboard date/time filters, screenshot deletion UI, and clearer online/offline state.
8. Implement signed client releases with pinned public key, package signature verification, staged install, health check, and rollback. Keep Update Client disabled until this is complete.
9. Add robust server-side login throttling if deployment changes from a single API worker.
10. Deploy to a real VPS, configure HTTPS and private bucket lifecycle rules, test backups and restore, and measure CPU/RAM.
11. Perform security review before installing on the primary workstation.

## 6. Storage planning

One composite screenshot every 20 seconds produces 180 screenshots/hour.

| Capture schedule | Screenshots over 90 days |
|---|---:|
| 8 hours/day | 129,600 |
| 24 hours/day | 388,800 |

At an illustrative 500 KB average original size, estimated original storage is 64.8 GB for 8 capture hours/day and 194.4 GB for continuous capture, before thumbnails and provider overhead. These are planning estimates only; measure representative images.

## 7. Deployment prerequisites

- Ubuntu LTS VPS with Docker Engine and Compose plugin.
- DNS name and inbound TCP 80/443 for Caddy TLS.
- Private S3-compatible bucket accessible from both server and desktop client.
- Unique database password and application secret.
- Owner password of at least 14 characters.
- Bucket lifecycle policy applied to originals/ and thumbnails/.
- Daily PostgreSQL backup and tested restore procedure.

No production credentials, cloud resources, installer binaries, or production deployment are included in this source branch.
