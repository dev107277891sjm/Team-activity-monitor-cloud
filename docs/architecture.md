# System Architecture

## 1. Approved configuration and design principles

The first release is a private, single-owner Work Activity System.

| Setting | Approved value |
|---|---|
| Desktop OS | Windows 10/11 |
| Capture interval | 20 seconds |
| Capture mode | All monitors together as one composite image per interval |
| Cloud retention | 90 days for screenshots, thumbnails, screenshot metadata, and activity timeline events |
| Image storage | Private S3-compatible object storage |
| Dashboard | One private owner account; no public registration or multi-user roles |

Design principles:

- Offline-first capture: network availability must never gate local capture.
- At-least-once delivery with idempotent server writes: retries must not create duplicate screenshots.
- Timestamp integrity: capture time is distinct from upload/receipt time.
- Low server overhead: image encoding and thumbnail generation happen on the desktop client, not the cloud API.
- Explicit user control: visible capture state, dashboard controls, and a local administrator emergency stop.
- Recoverability: reboot, crash, and network interruption must not silently discard queued screenshots.
- Least privilege: separate desktop capture from cloud API and service-management responsibilities.
- Single-owner privacy: only the provisioned owner can access the dashboard, device records, events, and screenshots.

## 2. High-level components

### 2.1 Windows service supervisor

A small Windows service starts automatically at system boot. Responsibilities:

- Read/create a stable installation ID and current boot-session identifier.
- Record system boot and service lifecycle events locally.
- Coordinate the interactive capture agent after a user session becomes available.
- Monitor the agent heartbeat and restart it after unexpected failure or termination.
- Poll the cloud command endpoint at a low frequency.
- Coordinate signed client updates and safe rollback.
- Keep a small local command/event queue for offline operation.

The service must not capture screenshots itself. Windows session isolation means desktop capture belongs in the logged-in user's interactive session. The interactive agent is launched in that session using a standard per-user logon task/session mechanism; the service supervises it without placing a UI in Session 0.

Configure normal Windows Service Control Manager startup and recovery actions. Do not use stealth, anti-debugging, process hiding, Task Manager blocking, or mechanisms that defeat an authorized administrator's stop/uninstall action.

### 2.2 Interactive desktop capture agent

The capture agent starts at user sign-in and runs in the user's interactive desktop session.

Responsibilities:

- Capture all connected monitors together every 20 seconds as one composite virtual-desktop image.
- Capture only while the user is signed in and the workstation is unlocked.
- Preserve monitor topology in virtual-desktop pixel coordinates: display bounds, dimensions, and relative positions. Mixed-DPI configurations are part of Windows acceptance testing; the initial metadata does not claim per-monitor DPI values.
- Handle negative monitor coordinates and gaps in the virtual desktop.
- Generate a UUID, UTC capture timestamp, monitor metadata, image dimensions, byte size, and SHA-256 digest.
- Encode the original locally and generate a smaller thumbnail locally.
- Persist the original image and metadata before attempting network upload.
- Maintain a durable SQLite queue and encrypted local image spool.
- Upload pending records oldest-first.
- Expose visible capture/sync status through a system-tray UI.
- Stop capture on an authorized dashboard command or local pause action.

One capture interval creates one screenshot record and one composite image, not one record per monitor. The full-resolution original is retained for viewing; the thumbnail is only for gallery previews.

### 2.3 Cloud API and private dashboard

A single FastAPI application serves:

- Owner login/logout and secure session management.
- One-time device enrollment and device revocation.
- Screenshot metadata creation and finalization.
- Short-lived object-storage upload/download URLs.
- Timeline and gallery queries.
- Device heartbeat and sync telemetry.
- Remote command creation and acknowledgement.
- Signed client release manifest and update metadata.
- Health and readiness endpoints.

Use server-rendered Jinja2 server-rendered templates and a small same-origin JavaScript enhancement for the initial dashboard. This avoids a separate Node/React build, static asset pipeline, and extra runtime service.

There is no public account-registration endpoint. Provision the single owner account through a controlled server-side bootstrap command. Device enrollment requires a short-lived, single-use pairing token generated for the owner.

### 2.4 Persistence and object storage

- **PostgreSQL:** the single owner account, devices, screenshot metadata, timeline events, command queue, client versions, and audit events.
- **Private S3-compatible object storage:** original composite screenshots and thumbnails.
- **Local SQLite:** durable offline capture queue and locally pending events.
- **Local encrypted spool:** image files waiting for successful cloud confirmation.

Image binaries are not stored in PostgreSQL. The database stores object keys and metadata. The bucket has no public-read access.

## 3. Composite capture and image encoding

At each 20-second tick:

1. Check that capture is enabled, the user is signed in, the workstation is unlocked, and local storage has capacity.
2. Enumerate current monitor geometry and DPI metadata.
3. Capture the full virtual-desktop bounding rectangle as one composite image, including all connected monitors.
4. Preserve monitor geometry metadata so the dashboard can explain the layout and the client can handle display topology changes.
5. Generate the original and a thumbnail locally.
6. Calculate dimensions, byte size, and SHA-256 digest.
7. Persist the image to the encrypted spool and insert its queue row in a durable SQLite transaction.

Original image encoding uses lossless WebP where the installed codec is supported, with PNG as a lossless fallback. Thumbnails use WebP. Benchmark representative multi-monitor images for readability, size, and client CPU before release. The original image—not the thumbnail—is used for full-resolution viewing.

The capture implementation must correctly handle mixed resolutions, mixed DPI scales, portrait displays, negative monitor coordinates, and gaps between monitors. The virtual-desktop image can contain empty space where the Windows display layout contains gaps; monitor metadata preserves the actual layout.

## 4. Capture upload flow

1. The agent wakes every 20 seconds and captures the composite desktop.
2. It creates a screenshot UUID and UTC `captured_at` timestamp.
3. It writes the original to the encrypted local spool and stores a SQLite queue row.
4. If online, the agent requests an upload authorization from the API.
5. The API returns a short-lived, narrowly scoped S3-compatible presigned upload URL.
6. The agent uploads the image directly to object storage.
7. The agent calls the API finalize endpoint with screenshot ID, object key, size, checksum, and monitor metadata.
8. The S3-compatible provider validates the signed Content-MD5 header during each PUT. The server checks object sizes and SHA-256 metadata at finalize time, then records the screenshot as available.
9. The server acknowledges the screenshot ID and checksum.
10. Only after valid acknowledgement does the agent mark the local row complete and remove the local spool file according to local policy.

The API does not proxy, decode, resize, or recompress full-size screenshot bodies. If the network drops at any point, the same screenshot UUID remains queued and can be retried. Upload and finalize operations are idempotent.

## 5. Offline synchronization

### Local queue states

- `pending`
- `authorizing`
- `uploading`
- `finalizing`
- `uploaded`
- `retry_wait`
- `failed_permanent` (only for validated, actionable permanent failures)

Every state transition is persisted. On restart, transient states are normalized to retryable states.

### Retry policy

Use exponential backoff with jitter and a bounded maximum interval. Initial schedule: 5s, 10s, 30s, 1m, 5m, then 15m maximum. Network recovery triggers an immediate retry attempt without a busy loop.

Upload the oldest pending captures first. Never delete an unacknowledged image. If the local spool reaches its configured quota, show a visible warning and pause capture rather than silently deleting pending data.

## 6. Timeline and reboot detection

The timeline records event time separately from server receipt time.

Event types include:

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
- `screenshot_captured`
- `screenshot_uploaded`
- `client_update_started`
- `client_update_completed`
- `client_update_failed`
- `remote_command_received`
- `device_revoked`
- `system_shutdown` (best effort only; not guaranteed during power loss)

At service startup, compare the current Windows boot-session identifier/boot time with the last locally recorded value. If it changed, create a `system_boot` event. Record user sign-in when the interactive session becomes available. The capture agent records its start and first-capture events.

Persist events locally before upload. Upload them after connectivity returns. The dashboard orders events by `occurred_at`, not `received_at`. This ensures an offline reboot appears at its original time after synchronization.

Cloud timeline events have a 90-day retention period. Account and device registration records remain until explicitly deleted or revoked.

## 7. Remote management command flow

Commands are stored server-side with a unique ID, device ID, validated type/parameters, creation/expiry timestamps, monotonic device sequence, requesting owner, acknowledgement status/result, and audit reference.

The service checks for commands periodically (30–60 seconds initially) and acknowledges each command. Commands are idempotent and expire when no longer safe to execute.

| Command | Behavior |
|---|---|
| `pause_capture` | Stop screenshot capture; keep supervisor and sync active. |
| `resume_capture` | Resume capture in the signed-in session. |
| `restart_agent` | Gracefully restart the interactive capture agent. |
| `stop_capture` | Stop capture and the interactive agent; leave the management service available. |
| `enable_client` | Re-enable capture according to policy. |
| `disable_client` | Disable capture and prevent agent launch until re-enabled. |
| `update_client` | Fetch and install a signed, approved release; rollback on failure. |
| `revoke_device` | Reject future uploads and commands for the device. |

A full stop of the management service cannot receive a remote command. The dashboard must distinguish **Stop Capture** from stopping the supervisor service. The local Windows administrator retains the ability to stop or uninstall the service.

### Update security

Verify a signed release manifest and package signature before installation. Stage the update, validate it, switch versions atomically where practical, and roll back if health checks fail. Never execute arbitrary shell commands received from the dashboard.

## 8. Retention and storage lifecycle

The approved cloud retention period is 90 days for:

- Original composite screenshots.
- Screenshot thumbnails.
- Screenshot metadata.
- Activity timeline events, including boot, sign-in, lock/unlock, capture, upload, network, and client lifecycle events.
- Command and operational audit history.

Use S3-compatible lifecycle rules to expire objects under original and thumbnail prefixes after 90 days. Use a daily lightweight maintenance command, invoked by a host systemd timer or equivalent scheduler, to delete corresponding expired database rows and event records. Test object and metadata expiry together in a staging bucket.

Local queued images are not subject to cloud expiration until they have been successfully uploaded and acknowledged. Account configuration and device registration records remain until the owner deletes them.

At 20-second intervals, one device generates 180 screenshots/hour. This is 129,600 screenshots over 90 days at an illustrative 8 capture hours/day, or 388,800 at continuous 24-hour capture. At a 500 KB average original size, that is approximately 64.8 GB or 194.4 GB respectively, before thumbnails and storage-provider overhead. Actual storage must be measured from representative multi-monitor captures.

## 9. API outline

### Owner authentication
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/session`

There is no public user-registration endpoint. The single owner account is created through a controlled bootstrap command.

### Devices
- `POST /api/v1/devices/enroll` — requires a short-lived, single-use owner-generated pairing token.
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

### Client releases and health
- `GET /api/v1/client/releases/current`
- `POST /api/v1/client/releases/{release_id}/report`
- `GET /healthz`
- `GET /readyz`

All dashboard endpoints require the single owner's authenticated session. All device endpoints require a valid device credential. Screenshot URLs are short-lived and authorized.

## 10. Data model

Initial PostgreSQL tables:

- `owner_account`: one login identity, password hash, account state, timestamps.
- `devices`: owner, device name, OS/build, install ID, last seen, revocation state, client version.
- `device_enrollment_tokens`: hashed, short-lived, single-use pairing tokens.
- `screenshots`: UUID, device ID, captured_at, uploaded_at, original/thumbnail object keys, checksum, size, dimensions, monitor-layout metadata.
- `activity_events`: event UUID, device ID, event type, occurred_at, received_at, safe metadata.
- `device_commands`: command UUID, device ID, sequence, type, payload, expiry, status, acknowledgement.
- `audit_events`: owner action, target, timestamp, request metadata.
- `client_releases`: version, platform, package location, manifest/signature metadata, release state.

Index screenshots by `(device_id, captured_at DESC)` and timeline events by `(occurred_at DESC)`. Apply 90-day retention to screenshots, timeline events, and operational audit history.

## 11. Dashboard information architecture

- Private login.
- Overview: capture state, recent activity, pending sync, storage usage, device health.
- Timeline: composite screenshots and system/session/network events in chronological order.
- Screenshot gallery: date/time filters, lazy-loaded thumbnails, full-resolution composite viewer.
- Devices: online/last-seen, client version, sync status, remote controls, revoke.
- Commands: pending/completed/expired command history.
- Settings: display timezone, local storage status, retention visibility, security/session settings.
- No user-management, organization, or public-registration pages.

Screenshots and thumbnails are never exposed through public object URLs. The dashboard requests short-lived signed URLs after authorization.

## 12. Deployment shape and resource target

Initial small deployment:

- One Ubuntu LTS VPS.
- 1–2 vCPU and 2 GB RAM as the initial planning target, subject to measurement.
- Caddy for TLS termination and reverse proxy.
- One FastAPI/Uvicorn application process initially.
- PostgreSQL with a small bounded connection pool.
- External private S3-compatible object storage.
- Docker Compose with restart policies.
- Daily PostgreSQL backups and tested restore procedure.
- Daily retention maintenance command.

Do not add Redis, Celery, Kubernetes, a separate frontend server, or a separate image-processing worker to the first release. Revisit only when measured workload requires them.
