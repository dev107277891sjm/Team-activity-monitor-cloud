# Implementation Plan — Windows Local Server

## 1. Approved baseline

| Setting | Decision |
|---|---|
| Server PC | Separate Windows 10 PC |
| Client PC | Windows 10/11 |
| Capture interval | 20 seconds |
| Capture mode | All monitors, one composite image |
| Live retention | 90 days |
| Database | PostgreSQL 16 on server PC |
| Image storage | Original and thumbnail as PostgreSQL BYTEA |
| API | Python 3.12 + FastAPI |
| Remote access | Tailscale Serve private HTTPS |
| Dashboard | One private owner account |
| Installer | Combined Server / Client / Both Windows package |

No VPS, S3 bucket, Docker Desktop, public database port, or router port forwarding is part of the primary setup.

## 2. Current implementation status

The Windows local-server and PostgreSQL BYTEA implementation has been merged into `main` through PR #5:

https://github.com/dev107277891sjm/Team-activity-monitor-cloud/pull/5

The primary deployment no longer requires a VPS or S3 bucket. The latest installer and server provisioning fixes are committed directly to `main`.

## 3. Work completed in this branch

- Updated SQLAlchemy Screenshot model with original image_data and thumbnail_data binary columns.
- Added Alembic migration 0002_screenshot_bytea with a guarded upgrade path from the earlier S3 schema.
- Replaced presigned S3 upload flow with authenticated prepare, original PUT, thumbnail PUT, and finalize endpoints.
- Added exact content-length and SHA-256 validation for binary uploads.
- Added authenticated binary image and thumbnail response endpoints.
- Updated dashboard gallery links to same-origin authenticated image routes.
- Updated gallery/timeline/list/delete/retention queries to avoid loading large BYTEA values when only metadata is required.
- Updated desktop sync to upload directly to the server API instead of S3.
- Removed S3 configuration from server settings and readiness checks.
- Reduced default PostgreSQL connection pool for a single-owner local host.
- Added Windows FastAPI service host, PostgreSQL setup script, Tailscale Serve helper, daily backup script, and safe server uninstaller.
- Added a combined Windows role-selection installer for Server, Client, or Both.
- Updated README and deployment documentation for the two-PC Windows deployment.
- Added API tests for binary uploads, checksum rejection, paused-device upload recovery, and owner-only image retrieval.

## 4. Validation status

The merged code passes Linux CI, including SQLite migration smoke tests, server unit tests, Python compilation/lint checks, and desktop queue tests. The Windows release workflow also passed: the three client executables built, the packaged agent started, the supervisor registered and unregistered with Windows Service Control Manager, server imports passed, PowerShell scripts parsed, and the combined package was uploaded. The downloaded ZIP passed integrity and SHA-256 verification. A full clean-machine Windows installation and end-to-end hardware test have not yet been completed.

| Area | Status |
|---|---|
| Existing main-branch baseline | Prior CI passed |
| New BYTEA API and migration | Implemented; Linux CI and clean SQLite migration tests passed |
| Client-to-API binary sync | Implemented; Linux CI and client queue tests passed |
| Windows server service | Windows release workflow passed; packaged service registration/unregistration smoke test passed |
| PostgreSQL 16 unattended setup | Added with explicit service name, policy-compliant service password, readiness wait, and low-resource profile; clean-machine test pending |
| Tailscale Serve helper | Added; tailnet test pending |
| Combined Windows installer | Final release artifact built and verified: ZIP integrity passed, all 54 SHA-256 entries matched, no Python cache files, environment example present |
| 90-day cleanup | Updated for BYTEA rows; CI test passed, 90-day runtime test pending |
| Database backup/restore | Script added; restore test pending |
| Production deployment | Not yet performed |

## 5. Next validation steps

1. Test server install on a clean Windows 10 22H2 VM with Python/PostgreSQL absent.
2. Verify PostgreSQL service startup, FastAPI service, database migration, owner bootstrap, and automatic startup after reboot.
5. Verify PostgreSQL service, FastAPI service, database migration, owner bootstrap, and automatic startup after reboot.
6. Test server health endpoints and ensure PostgreSQL and API are not exposed beyond loopback.
7. Test Tailscale Serve from a second device and verify private HTTPS access.
8. Install the client on a separate Windows VM and enroll using the Tailscale HTTPS URL.
9. Test 20-second composite capture, offline queue, network recovery, checksum validation, screenshot gallery, and timeline.
10. Test 90-day cleanup against old screenshot BYTEA values.
11. Create a database backup, restore it to a separate PostgreSQL instance, and verify original/thumbnail viewing.
12. Measure server idle and upload CPU/RAM and monitor disk/WAL growth with representative multi-monitor screenshots.

## 6. Capacity and hardware planning

At 20-second intervals, a client creates 180 screenshots/hour:
- 8 capture hours/day for 90 days: 129,600 screenshots.
- 24-hour capture for 90 days: 388,800 screenshots.

At an illustrative 500 KB average original image, original bytes alone are about 64.8 GB for 8 capture hours/day or 194.4 GB for 24-hour capture. Add thumbnails, PostgreSQL overhead, WAL, and backup space. Measure actual captures before deciding disk size. A separate backup drive is strongly recommended.

## 7. Production release gate

Do not install this build on the primary server/client PCs until CI, clean Windows installation, Tailscale remote access, offline recovery, retention, and backup/restore tests have passed. Signed self-update remains disabled.
