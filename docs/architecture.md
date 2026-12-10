# System Architecture

## 1. Context and design principles

Team Activity Monitor Cloud is a single-user-first system for collecting the user's own desktop activity screenshots and reviewing them remotely.

The design prioritizes:

- Offline-first capture: network availability must never gate screenshot capture.
- At-least-once delivery with idempotent server writes: retries must not create duplicate screenshots.
- Timestamp integrity: capture time is distinct from upload time.
- Low server overhead: do not decode, resize, or recompress full-size images on the cloud API path.
- Explicit user control: visible capture state, dashboard controls, and a local administrator emergency stop.
- Recoverability: reboot, crash, and network interruption must not silently discard queued screenshots.
- Least privilege: separate desktop capture from cloud API and service-management responsibilities.

## 2. High-level components

### 2.1 Windows service supervisor

A small Windows service starts automatically at system boot. Its responsibilities are limited to:

- Generate/read a stable installation ID and current boot-session identifier.
- Record system boot and service lifecycle events locally.
- Start the per-user capture agent after an interactive user session becomes available.
- Monitor the agent heartbeat and restart it after unexpected failure.
- Poll the cloud command endpoint at a low frequency.
- Coordinate signed client updates and safe rollback.
- Keep a small local command/event queue for offline operation.

The service must not capture screenshots itself. Windows session isolation means desktop capture belongs in the logged-in user's session.

Configure normal Windows Service Control Manager recovery actions for unexpected service failures. Do not use stealth, anti-debugging, process hiding, Task Manager blocking, or mechanisms that defeat an authorized administrator's stop/uninstall action.

### 2.2 Interactive desktop capture agent

The capture agent starts at user sign-in and runs in the user's interactive desktop session.

Responsibilities:

- Capture all configured monitors every 20 seconds by default.
- Respect configured exclusions and pause when the workstation is locked.
- Generate a UUID, UTC capture timestamp, monitor metadata, image dimensions, byte size, and SHA-256 digest.
- Generate a dashboard thumbnail locally.
- Persist the original image and metadata before attempting network upload.
- Maintain a durable SQLite queue.
- Upload pending records oldest-first.
- Expose visible status through a system-tray UI.
- Stop capture on an authorized dashboard command or local pause action.

The tray UI should not offer an ordinary Exit menu item. It should show a clear capture indicator, sync state, pending count, and a link to the dashboard. Local administrator controls remain available through standard Windows service and uninstall mechanisms.

### 2.3 Cloud API and dashboard

A single FastAPI application serves:

- Authentication and session management.
- Device registration and revocation.
- Screenshot metadata creation and finalization.
- Short-lived object-storage upload/download URLs.
- Timeline and gallery queries.
- Device heartbeat and telemetry.
- Remote command creation and acknowledgement.
- Client release manifest and update metadata.
- Server health and readiness endpoints.

Use server-rendered Jinja2 templates with HTMX for the initial dashboard. This avoids a separate Node/React build, static asset pipeline, and extra runtime service.

### 2.4 Persistence and object storage

- **PostgreSQL:** users, devices, screenshot metadata, timeline events, command queue, client versions, audit events.
- **S3-compatible object storage:** original screenshots and thumbnails.
- **Local SQLite:** durable offline capture queue and locally pending events.
- **Local encrypted spool:** image files waiting for successful cloud confirmation.

Image binaries should not be stored in PostgreSQL for the normal design. The database stores object keys and metadata.

## 3. Capture and upload flow

1. The agent wakes on the configured capture interval.
2. It checks pause state, lock state, exclusions, and available local disk space.
3. It captures the configured monitor set.
4. It creates the original image and thumbnail locally.
5. It writes the image to the encrypted spool and inserts a SQLite queue row in a durable transaction.
6. If online, the agent requests an upload authorization from the API.
7. The API returns a short-lived, narrowly scoped object-storage upload URL.
8. The agent uploads the image directly to object storage.
9. The agent calls the API finalize endpoint with screenshot ID, object key, size, and checksum.
10. The server verifies metadata and records the screenshot as available.
11. The server acknowledges the screenshot ID and checksum.
12. Only after a valid acknowledgement does the agent mark the local row complete and remove the local spool file according to retention policy.

If the network drops at any point, the row remains pending and the process retries later. Repeated upload/finalize requests use the same screenshot UUID and are idempotent.

## 4. Offline synchronization

### Local queue states

- `pending`
- `authorizing`
- `uploading`
- `finalizing`
- `uploaded`
- `retry_wait`
- `failed_permanent` (only for validated, actionable permanent failures)

Every state transition is persisted. On process restart, transient states are normalized back to a retryable state.

### Retry policy

Use exponential backoff with jitter and a bounded maximum interval. A suggested initial schedule is 5s, 10s, 30s, 1m, 5m, then 15m maximum. Network recovery should trigger an immediate retry attempt, but the retry loop must not spin continuously.

The oldest pending captures are uploaded first. The client must never delete an unacknowledged image. If the spool reaches its configured quota, show a visible warning and pause capture rather than silently deleting pending data.

## 5. Timeline and reboot detection

The timeline records event time separately from server receipt time.

Suggested event types:

- `system_boot`
- `user_logon`
- `user_logoff`
- `workstation_locked`
- `workstation_unlocked`
- `service_started`
- `capture_agent_started`
- `capture_started`
- `capture_paused`
- `capture_resumed`
- `capture_agent_crashed`
- `capture_agent_restarted`
- `network_offline`
- `network_online`
- `screenshot_uploaded`
- `client_update_started`
- `client_update_completed`
- `client_update_failed`
- `remote_command_received`
- `device_revoked`
- `system_shutdown` (best effort; not guaranteed during power loss)

At service startup, compare the current Windows boot-session identifier / boot time with the last locally recorded value. If it changed, create a `system_boot` event. The service records user sign-in when the interactive session becomes available. The capture agent records its own start and first-capture events.

Events are queued locally and uploaded after connectivity returns. The dashboard uses the original event timestamp, not the later upload timestamp. This ensures an offline reboot still appears at the correct position on the timeline.

## 6. Remote management command flow

Commands are stored server-side with:

- Unique command ID.
- Device ID.
- Command type and validated parameters.
- Creation and expiry timestamps.
- Monotonic device command sequence.
- Requesting dashboard user.
- Acknowledgement status and result.
- Audit event reference.

The service checks for commands periodically (suggested 30–60 seconds) and acknowledges each command. Commands are idempotent and expire if they are no longer safe to execute.

Supported commands:

| Command | Behavior |
|---|---|
| `pause_capture` | Stop screenshot capture; keep supervisor and sync active. |
| `resume_capture` | Resume capture in the signed-in session. |
| `restart_agent` | Gracefully restart the interactive capture agent. |
| `stop_client` | Stop capture and the interactive agent; leave the management service available. |
| `enable_client` | Re-enable capture according to policy. |
| `disable_client` | Disable capture and prevent agent launch until re-enabled. |
| `update_client` | Fetch and install a signed, approved release; rollback on failure. |
| `revoke_device` | Reject future uploads and commands for the device. |

A full stop of the management service cannot receive a remote command. The dashboard should clearly distinguish stopping capture from stopping the service itself. The local Windows administrator remains able to stop or uninstall the service.

### Update security

Updates must come from a configured trusted release source. Verify a signed manifest and package signature before installation. Stage the update, validate it, switch versions atomically where practical, and roll back if health checks fail. Never execute arbitrary shell commands received from the dashboard.

## 7. API outline

### Authentication
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/session`

### Devices
- `POST /api/v1/devices/register`
- `GET /api/v1/devices`
- `POST /api/v1/devices/{device_id}/heartbeat`
- `POST /api/v1/devices/{device_id}/revoke`

### Screenshot ingestion
- `POST /api/v1/screenshots/prepare-upload`
- `POST /api/v1/screenshots/{screenshot_id}/finalize`
- `GET /api/v1/screenshots`
- `GET /api/v1/screenshots/{screenshot_id}`
- `GET /api/v1/screenshots/{screenshot_id}/download-url`
- `DELETE /api/v1/screenshots/{screenshot_id}`

### Timeline and commands
- `POST /api/v1/events/batch`
- `GET /api/v1/timeline`
- `GET /api/v1/devices/{device_id}/commands/next`
- `POST /api/v1/commands/{command_id}/acknowledge`
- `GET /api/v1/devices/{device_id}/sync-status`

### Client releases
- `GET /api/v1/client/releases/current`
- `POST /api/v1/client/releases/{release_id}/report`

### Health
- `GET /healthz`
- `GET /readyz`

All device endpoints require a device credential. All dashboard endpoints require an authenticated user session and authorization checks.

## 8. Data model

Initial PostgreSQL tables:

- `users`: login identity, password hash, account state, timestamps.
- `devices`: owner, device name, OS/build, install ID, last seen, revocation state, client version.
- `screenshots`: UUID, user/device IDs, captured_at, uploaded_at, object keys, checksum, size, dimensions, monitor metadata.
- `activity_events`: event UUID, user/device IDs, event type, occurred_at, received_at, safe metadata.
- `device_commands`: command UUID, device ID, sequence, type, payload, expiry, status, acknowledgement.
- `audit_events`: dashboard actor, action, target, timestamp, request metadata.
- `client_releases`: version, platform, package location, manifest/signature metadata, release state.

Index screenshots by `(user_id, captured_at DESC)`, `(device_id, captured_at DESC)`, and timeline events by `(user_id, occurred_at DESC)`.

## 9. Dashboard information architecture

- Login.
- Overview: capture state, recent activity, pending sync, storage, device health.
- Timeline: screenshots and system/session/network events in chronological order.
- Screenshot gallery: date/time/device filters, lazy-loaded thumbnails, full-size viewer.
- Devices: online/last-seen, client version, sync status, remote controls, revoke.
- Commands: pending/completed/expired command history.
- Settings: capture interval, monitor selection, retention, exclusions, session settings.
- Security: password/session controls, optional MFA, audit log.

Screenshots and thumbnails are never exposed through public object URLs. The dashboard requests short-lived signed URLs after authorization.

## 10. Deployment shape

Initial small deployment:

- One Ubuntu LTS VPS.
- Caddy for TLS termination and reverse proxy.
- One FastAPI/Uvicorn application process initially.
- PostgreSQL with a small connection pool.
- External S3-compatible object storage.
- Docker Compose with restart policies.
- Daily PostgreSQL backups and object-storage lifecycle/versioning policy.

Do not add Redis, Celery, Kubernetes, a separate frontend server, or a separate image-processing worker to the first release. Revisit only when measured workload requires them.
