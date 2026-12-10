# Implementation Plan

## 1. Approved baseline

This plan implements the approved first release:

| Decision | Baseline |
|---|---|
| Desktop OS | Windows 10/11 |
| Capture interval | 20 seconds |
| Capture mode | All monitors together, one composite image per interval |
| Cloud retention | 90 days for screenshots, thumbnails, screenshot metadata, and activity timeline events |
| Image storage | Private S3-compatible object storage |
| Dashboard access | One private owner account; no public registration or multi-user roles |
| Desktop behavior | Windows service at boot; interactive agent at user sign-in; offline-first queue |
| Cloud stack | FastAPI, PostgreSQL, Jinja2, HTMX, Caddy, Docker Compose |
| Server resource target | Begin with 1–2 vCPU and 2 GB RAM; benchmark before scaling |

No application code is included in this planning stage.

## 2. Delivery principles

- Build and verify each layer before adding the next.
- Keep image processing on the Windows client, never on the cloud API upload path.
- Upload image data directly to S3-compatible storage using short-lived, narrowly scoped presigned URLs.
- Keep the dashboard and object bucket private.
- Make all screenshot and event ingestion idempotent.
- Preserve local queued data until the server confirms successful storage.
- Keep the Windows service supervisor separate from the interactive desktop capture agent.
- Use standard, visible Windows service and scheduled-task mechanisms; preserve local administrator stop and uninstall controls.
- Do not add Redis, Celery, Kubernetes, a separate frontend runtime, or an image-processing worker to the MVP without measured need.

## 3. Phased implementation

### Phase 0 — Architecture and repository baseline

**Status: Complete**

- Record approved configuration and system boundaries.
- Document data flow, Windows lifecycle, API surface, security controls, retention, and acceptance criteria.
- Establish the implementation plan and repository documentation.

**Exit gate:** Architecture and scope are approved; no unresolved product choice blocks the server foundation.

### Phase 1 — Cloud foundation

**Deliverables**
- FastAPI application structure and configuration management.
- PostgreSQL schema, SQLAlchemy models, and Alembic migrations.
- Health/readiness endpoints.
- Docker Compose development deployment.
- Caddy HTTPS/reverse-proxy configuration.
- Structured logs with secrets and screenshot contents excluded.
- Basic test and lint configuration.

**Acceptance**
- Application starts reproducibly from documented commands.
- Database migrations can be applied to an empty database.
- Health and readiness checks correctly reflect application/database state.
- Secrets are injected through environment/secrets configuration and are not committed.

### Phase 2 — Private account and device identity

**Deliverables**
- One-time owner-account bootstrap command.
- Password login/logout and secure server-side sessions.
- Argon2id password hashing, CSRF protection, login throttling, secure cookie settings.
- No public registration endpoint.
- Device registration, per-device credential issuance, rotation, and revocation.
- Optional TOTP MFA design; enable after core login is stable.
- Recovery procedure using a controlled server-side CLI, not an unauthenticated public reset flow.

**Acceptance**
- Exactly one owner account can be provisioned.
- Anonymous users cannot access dashboard pages, APIs, or screenshots.
- Revoked device credentials are rejected.
- Session logout and expiry invalidate access.
- Passwords and tokens never appear in logs.

### Phase 3 — Screenshot ingestion, S3 storage, and retention

**Deliverables**
- S3-compatible storage adapter configured by endpoint, region, bucket, and credentials.
- Private bucket and separate object prefixes for originals and thumbnails.
- Prepare-upload API issuing short-lived presigned URLs.
- Direct client-to-object-storage upload.
- Idempotent screenshot finalize endpoint with checksum and size validation.
- Screenshot metadata and monitor-layout schema.
- Authenticated, short-lived screenshot viewing/download URLs.
- 90-day object lifecycle rules for originals and thumbnails.
- Daily lightweight database cleanup for screenshot metadata and activity events at 90 days.
- Cleanup of abandoned multipart uploads and incomplete temporary objects.

**Acceptance**
- The API does not proxy or decode full image bodies.
- Upload retry/finalize retry does not create duplicate records.
- A screenshot is visible only after successful finalize.
- Expired or unauthorized object access is denied.
- Objects and associated activity metadata expire according to the 90-day policy.
- Manual deletion removes both original and thumbnail and marks/removes metadata consistently.

### Phase 4 — Timeline and dashboard MVP

**Deliverables**
- Single-owner dashboard layout and login page.
- Overview: device status, last seen, capture state, pending uploads, recent events.
- Unified timeline for screenshots, system boot, sign-in, lock/unlock, service/agent lifecycle, network, and remote commands.
- Screenshot gallery with date/time filters and lazy-loaded thumbnails.
- Full-size composite screenshot viewer.
- Device detail and revocation view.
- Remote command history.
- User settings for display timezone and retention visibility; capture interval remains the approved 20-second default in the first release.

**Acceptance**
- Timeline orders by event occurrence time, not upload/receipt time.
- Offline events appear in their original chronological position after sync.
- Dashboard does not expose public object URLs.
- Queries are paginated and indexed.
- No continuously running high-frequency polling is required.

### Phase 5 — Windows capture agent and offline queue

**Deliverables**
- Windows 10/11 installer and transparent service registration.
- Windows service supervisor configured for automatic startup at boot.
- Interactive capture agent launched at user sign-in through a standard per-user scheduled task/session mechanism.
- All-monitor virtual-desktop capture as one composite image per 20-second interval.
- Monitor topology metadata, including display bounds, dimensions, relative positions, and DPI information.
- Local image encoding and thumbnail generation.
- SQLite durable queue and encrypted local image spool.
- DPAPI-protected local key material and restrictive local file ACLs.
- Network-aware retry with exponential backoff and jitter.
- Visible tray status and pause control.
- Boot, sign-in, sign-out, lock/unlock, service, agent, network, capture, and upload event recording.
- Device heartbeat and sync status.

**Image format decision**
- Use lossless WebP for original composite screenshots where the installed codec is supported; use PNG as the lossless fallback.
- Generate smaller WebP thumbnails locally.
- Benchmark actual multi-monitor captures for readability, output size, and client CPU before release.
- Keep the original image available; do not rely on the thumbnail for full-resolution viewing.

**Acceptance**
- The client captures one composite image for all connected monitors every 20 seconds while the user is signed in and the workstation is unlocked.
- Different resolutions, DPI scales, negative monitor coordinates, and gaps in the virtual desktop are handled correctly.
- A 30-minute network outage does not stop capture.
- Reconnection uploads pending screenshots oldest-first without duplicates.
- Process restart and Windows reboot recover the queue.
- No local queued image is deleted before server acknowledgement.
- Disk quota exhaustion produces a visible warning and safe pause, never silent data loss.
- A reboot performed offline is visible in the dashboard after later synchronization with its original timestamp.

### Phase 6 — Remote management and signed updates

**Deliverables**
- Device-scoped, expiring, typed, idempotent command queue.
- Pause/resume capture.
- Restart interactive agent.
- Stop capture agent while keeping the supervisor available.
- Disable/re-enable capture.
- Device revoke.
- Signed release manifest and package verification.
- Staged update, health check, and rollback.
- Command acknowledgement, error reporting, and audit trail.

**Acceptance**
- Commands execute only on the intended registered device.
- Expired, duplicate, malformed, and unknown commands are rejected safely.
- A stop-capture command leaves the management supervisor available.
- An update with an invalid signature is rejected.
- A failed update rolls back to the last healthy version.
- Arbitrary remote shell execution is not supported.

### Phase 7 — Production deployment and hardening

**Deliverables**
- Small Ubuntu VPS deployment with Docker Compose and Caddy.
- External S3-compatible bucket with private access and 90-day lifecycle policy.
- Daily PostgreSQL backups and a tested restore procedure.
- Monitoring for API errors, database availability, object-storage errors, device last-seen, queue backlog, disk usage, and backup age.
- Windows installer signing and release process.
- End-to-end reliability/security test suite.
- Resource and storage benchmark report.

**Acceptance**
- Reproducible deployment from documented configuration.
- HTTPS enforced.
- Private bucket and dashboard verified.
- Backup restoration tested.
- CPU/RAM measured at idle and during expected upload/query activity.
- 90-day retention verified in a staging bucket before production enablement.

## 4. Storage capacity planning

At one composite screenshot every 20 seconds:

- 3 screenshots/minute.
- 180 screenshots/hour.
- 4,320 screenshots/day if capture ran continuously.
- 388,800 screenshots per device over 90 days at 24-hour capture.
- 129,600 screenshots per device over 90 days at an illustrative 8 capture hours/day.

Approximate original-image storage before thumbnails and provider overhead:

| Average original size | 8 hours/day for 90 days | 24 hours/day for 90 days |
|---:|---:|---:|
| 250 KB | 32.4 GB | 97.2 GB |
| 500 KB | 64.8 GB | 194.4 GB |
| 1 MB | 129.6 GB | 388.8 GB |

These are planning examples, not measured sizes or a promise of actual compression. Multi-monitor resolution, desktop content, and encoding settings determine the real average. The Phase 5 benchmark must measure representative images before finalizing the storage budget. Thumbnails add storage; object lifecycle and database cleanup must be tested together.

## 5. Delivery order and dependencies

1. Cloud foundation.
2. Single-owner authentication and device identity.
3. S3 upload/finalize, metadata, and retention.
4. Dashboard timeline and gallery.
5. Windows capture agent and offline synchronization.
6. Remote commands and signed updates.
7. Installer, deployment, backup, security, and performance hardening.

The dashboard can be developed against simulated device events before the Windows agent is complete. The Windows agent should integrate against a staging API and staging bucket before any production credentials are installed.

## 6. Explicitly out of scope

- Multi-user organizations, roles, and public registration.
- Linux/macOS clients.
- Hidden capture, blocking Task Manager, or defeating authorized administrator control.
- Keylogging, microphone, webcam, or credential collection.
- AI classification, OCR, productivity scoring, or employee analytics.
- Arbitrary remote shell commands.
- High-availability clusters or Kubernetes for the first release.

## 7. Current status

Planning and documentation only. No source code, installer, live server, cloud bucket, or credentials have been created by this plan. Implementation begins only after the planning stage is accepted.
