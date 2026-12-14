# System Architecture — Local Windows Server

## 1. Approved deployment

The primary deployment is a dedicated Windows 10 PC acting as the server. A separate Windows 10/11 PC runs the desktop capture client. No VPS is required.

| Setting | Decision |
|---|---|
| Server OS | Windows 10 22H2 (Windows 11 preferred when available) |
| Client OS | Windows 10/11 |
| Screenshot interval | 20 seconds |
| Capture mode | All connected monitors as one composite image |
| Live retention | 90 days |
| Screenshot storage | PostgreSQL BYTEA binary columns |
| Database | PostgreSQL 16 on the server PC |
| API/dashboard | Python 3.12, FastAPI, Uvicorn |
| Server binding | 127.0.0.1:8765 |
| Remote access | Private Tailscale Serve HTTPS within one tailnet |
| Dashboard | One private owner account |

The server PC must stay powered on, awake, connected to the network, and have adequate disk space. Use wired Ethernet where practical and configure Windows power settings to prevent sleep while plugged in.

## 2. High-level topology

    Windows client PC
      Capture agent + tray + supervisor
      Encrypted local image spool + SQLite queue
                 |
                 | HTTPS through Tailscale tailnet
                 v
    Tailscale Serve on server PC
      Private HTTPS hostname
                 |
                 | local reverse proxy
                 v
    FastAPI Windows service (127.0.0.1:8765)
                 |
                 v
    PostgreSQL 16 (localhost only)
      screenshot image_data BYTEA
      screenshot thumbnail_data BYTEA
      owner, devices, events, commands, audit

PostgreSQL is never exposed to the LAN or public internet. The API also binds to loopback; remote browser and client traffic reaches it through Tailscale Serve. Do not configure router port forwarding or Tailscale Funnel.

## 3. Server components

### 3.1 Windows server service

A Python/pywin32 Windows service starts automatically at boot and runs one Uvicorn worker. It:
- Loads protected configuration from ProgramData.
- Starts FastAPI on 127.0.0.1:8765.
- Uses one small async SQLAlchemy connection pool.
- Writes rotating application logs under ProgramData.
- Restarts through Windows Service Control Manager recovery actions.
- Exposes health and readiness endpoints.

The service does not capture the server PC's desktop. The server and capture client are separate roles unless the owner deliberately installs both on one machine.

### 3.2 PostgreSQL

PostgreSQL 16 is installed as a Windows service and listens on loopback only. The application uses a dedicated database role rather than the postgres superuser.

The default resource profile uses a small database pool (3 connections plus at most 2 overflow) and one API worker. No Redis, Celery, Kubernetes, Docker Desktop, or image worker is required.

### 3.3 Private remote access

Tailscale Serve proxies HTTPS requests from the owner's tailnet to the local API. The server PC and every remote client/viewing device must be signed into the same tailnet. Tailscale Serve requires HTTPS certificates enabled for the tailnet.

The desktop client uses the Tailscale HTTPS hostname as its API base URL. The server's own browser may use localhost. If Tailscale is unavailable, remote dashboard access is unavailable, but the client continues queuing screenshots locally.

## 4. Desktop client

The capture agent starts after user sign-in in the interactive Windows session. A small Windows service supervisor starts at boot and supervises the agent. The capture agent:
- Captures the full virtual desktop every 20 seconds as one composite image.
- Captures only while the user is signed in and the workstation is unlocked.
- Generates the original and thumbnail locally.
- Records UTC capture time, dimensions, monitor geometry, content type, byte sizes, and SHA-256 hashes.
- Writes encrypted original/thumbnail files and queue metadata before any network attempt.
- Uses SQLite for durable queue state and DPAPI-protected encryption key material.
- Uploads oldest pending captures first.
- Retries after network loss and recovers interrupted work after reboot.
- Removes local spool files only after the server acknowledges a completed database write.

The visible tray shows status and supports local pause/resume. The local administrator retains standard Windows stop and uninstall controls.

## 5. Screenshot storage and upload protocol

### Database schema

The screenshots table stores metadata and binary image payloads:
- image_data BYTEA: original compressed composite screenshot.
- thumbnail_data BYTEA: smaller gallery preview.
- content_type and thumbnail_content_type.
- SHA-256 checksums and exact byte sizes.
- device ID, capture time, upload time, dimensions, monitor layout, and status.

PostgreSQL BYTEA is a binary column type; it is not a Base64 text string. This avoids Base64's approximately 33% expansion.

### Upload flow

1. Client captures, compresses, encrypts locally, and commits the screenshot queue row.
2. Client decrypts the spool file in memory for transport and calls the authenticated prepare-upload endpoint with metadata and hashes.
3. Server validates the device, capture policy, image type, maximum sizes, screenshot UUID, and metadata consistency. It creates or finds a pending metadata row.
4. Client PUTs original bytes and thumbnail bytes to two authenticated API endpoints.
5. Server streams each request body in bounded chunks, checks exact expected length and SHA-256, then stores the binary payload in the corresponding BYTEA column.
6. Client calls finalize. Server checks that both BYTEA values exist and have the expected lengths, then marks the screenshot available.
7. Server confirms completion; only then does the client delete the encrypted local spool files and queue row.

Prepare, upload, and finalize requests are idempotent. A paused device may finish uploads already prepared before the pause, but cannot start new screenshot records.

### Memory and query efficiency

- The server does not decode, resize, or recompress uploaded images.
- Upload request bodies are bounded by the declared size and configured maximum.
- Gallery, timeline, and screenshot-list queries select metadata columns only; they do not load BYTEA fields.
- Original-image and thumbnail endpoints select only the requested binary column.
- Deletes and retention use bulk SQL deletes rather than loading image blobs into Python memory.

## 6. Offline synchronization

The local queue uses pending, uploading, and retry_wait states. At startup, interrupted uploads are reset to retryable state. Retries use bounded exponential backoff. Uploads are oldest-first. Network availability never gates local capture.

If the local spool reaches its quota, the client warns and pauses capture instead of deleting pending images. Reconnection triggers synchronization. Offline events keep their original UTC occurred_at time and are uploaded later.

## 7. Timeline and reboot detection

The client queues:
- system_boot
- user_logon and user_logoff
- workstation_locked and workstation_unlocked
- service_started and capture_agent_started
- capture_agent_crashed and capture_agent_restarted
- network_offline and network_online
- screenshot_captured and screenshot_uploaded
- capture_paused and capture_resumed

The boot event is generated from the Windows boot time/session identifier and queued locally. The dashboard orders events by occurred_at, not receipt time. A clean shutdown event is best effort only.

## 8. Dashboard and API security

- One owner account, provisioned through a CLI; no public registration.
- Argon2id password hashing, secure session cookies, CSRF checks, login throttling, and session expiry.
- Per-device credentials and one-time, short-lived enrollment tokens.
- All screenshot image routes require the owner's authenticated session.
- Binary image responses use private/no-store cache headers and nosniff.
- Device upload endpoints require a device bearer credential and verify SHA-256 and byte length.
- Remote commands are typed, device-scoped, expiring, and audited.
- No arbitrary remote shell or Python execution.
- Signed self-update remains disabled until release signatures and rollback are implemented.

## 9. Retention, backups, and capacity

The daily Windows retention task deletes screenshot rows and their BYTEA data, timeline events, commands, and operational audit records older than 90 days. PostgreSQL reclaims freed pages for reuse through vacuum/autovacuum; deleting old rows does not necessarily shrink the physical database file immediately.

At 20-second intervals:
- 8 capture hours/day for 90 days: 129,600 screenshots.
- 24-hour capture for 90 days: 388,800 screenshots.

At an illustrative 500 KB average original image, original payload alone is approximately 64.8 GB or 194.4 GB respectively. Thumbnails, database overhead, WAL, and backups require more capacity. Measure actual multi-monitor images and retain ample free disk space.

A daily PostgreSQL custom-format backup is scheduled. Backups contain screenshots and can be large; the default backup directory uses D: if present, otherwise ProgramData on the same drive. Configure a separate physical disk or external destination. Backup retention is a separate recovery policy and can temporarily retain screenshots beyond the live 90-day period.

## 10. Windows installation package

The combined Windows release artifact contains:
- Client executables and client installer.
- Server source, Windows service, and server installer.
- Root role-selection installer and CMD launcher.
- Build metadata and SHA-256 checksums.

The owner selects Server, Client, or Both. Server setup installs Python 3.12 and PostgreSQL 16 through Windows Package Manager if missing, provisions the app database and owner, registers the Windows service, and creates scheduled retention/backup tasks.

## 11. Operational assumptions and risks

- Server PC remains on and awake. If it is powered off or disconnected, remote access stops.
- Tailscale must be installed and connected on server and client devices for remote access.
- Client captures continue locally during internet loss and sync later.
- A single local server is not high availability; disk failure or theft can interrupt service. Maintain external backups.
- Windows 10 standard support ended on 14 October 2025. Use eligible ESU or upgrade to Windows 11.
- Before production, test installation, reboot recovery, offline capture, upload retry, restore, retention, and remote access on the actual hardware.
