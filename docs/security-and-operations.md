# Security, Operations, and Resource Budget

## 1. Authentication and authorization

### Dashboard users

- Use Argon2id for password hashing.
- Use secure server-side sessions with random, high-entropy session identifiers.
- Set cookies as Secure, HttpOnly, and SameSite.
- Enforce CSRF protection on state-changing browser requests.
- Rate-limit login attempts and add progressive delays.
- Support session expiration and explicit logout.
- Add optional MFA after the MVP.
- Never store plaintext passwords or session tokens in logs.

### Desktop devices

- Issue a unique credential per registered installation.
- Store Windows credentials using Windows Credential Manager or DPAPI-protected storage.
- Support server-side revocation and credential rotation.
- Scope device credentials to that device and its permitted API operations.
- Do not place cloud administrator credentials in the desktop package.

### Screenshot access

- Keep object-storage buckets private.
- Use short-lived signed URLs or an authenticated image proxy.
- Authorize every screenshot lookup against the authenticated user and device.
- Do not put public image URLs in dashboard HTML or logs.
- Apply retention and deletion policies consistently to originals and thumbnails.

## 2. Local data protection

- Encrypt pending screenshot files at rest.
- Protect the local encryption key with Windows DPAPI for the installed user/machine context.
- Restrict local data directory ACLs to the service identity and authorized user.
- Store only required metadata in SQLite.
- Avoid logging image contents, credentials, tokens, or sensitive screenshot metadata.
- On successful server acknowledgement, remove the local spool copy according to the configured local retention policy.

## 3. Remote command and update security

- Commands must be typed, schema-validated, device-scoped, expiring, and idempotent.
- Keep an audit record for every command and acknowledgement.
- Reject unknown command types and unexpected parameters.
- Do not implement arbitrary shell or Python execution from the dashboard.
- Verify signed release manifests and package signatures before installation.
- Stage updates and perform a health check.
- Roll back automatically if the new agent fails to become healthy.
- Never accept an update package from an arbitrary URL supplied in a command payload.

## 4. Process lifecycle and local control

The Windows service supervisor uses normal Service Control Manager startup and recovery features. It can recover the interactive agent after an unexpected crash or process termination.

The client must not conceal itself, block Task Manager, tamper with security tools, or prevent an authorized local administrator from stopping or uninstalling it. The tray UI can omit a casual Exit option, but local administrator control remains available.

The dashboard's Stop Client action stops capture and the interactive agent while leaving the small supervisor service running for future remote commands. A stopped supervisor cannot receive remote commands; the dashboard must explain this distinction.

## 5. Timeline integrity

- Store event time in UTC and retain the source timezone/offset where useful for display.
- Store server receipt time separately.
- Generate boot events locally using a Windows boot-session identifier or boot time.
- Persist events before attempting upload.
- Upload event batches idempotently.
- Do not rely on a clean shutdown event; power loss and forced reboot can prevent it.
- The dashboard displays event time, not ingestion time, and can indicate delayed synchronization.

## 6. Low-resource server profile

### Initial target

For a single user and one or a few desktop devices:

- 1–2 vCPU VPS.
- 2 GB RAM as the initial planning target.
- Ubuntu LTS.
- One FastAPI/Uvicorn process initially.
- PostgreSQL with a small bounded connection pool.
- External S3-compatible image storage.
- Caddy for HTTPS and reverse proxy.
- Docker Compose with restart policies.

This is a starting estimate, not a performance guarantee. Measure actual idle, heartbeat, screenshot metadata, and gallery-query workloads before sizing up.

### Keep server work small

- Desktop client performs image compression and thumbnail generation.
- Client uploads image data directly to object storage using short-lived URLs.
- API validates metadata and writes a small database record.
- No image decoding or thumbnail generation on the API request path.
- Use indexed, paginated queries.
- Use bounded database connections and short request timeouts.
- Avoid Redis, Celery, Kubernetes, and a separate frontend service for the MVP.
- Use a lightweight heartbeat and command polling interval.
- Do not run a constant dashboard polling loop when the user is not viewing the page.

## 7. Backups and retention

- Back up PostgreSQL daily and test restoration.
- Enable object-storage versioning or an equivalent recovery policy where affordable.
- Apply configurable lifecycle rules for original screenshots and thumbnails.
- Ensure deletion requests remove both original and thumbnail objects.
- Keep operational logs small and rotate them.
- Monitor disk usage, database size, object-storage usage, API errors, and last successful backup.

## 8. Operational health checks

- `/healthz`: process is responding.
- `/readyz`: database and required storage configuration are usable.
- Device heartbeat: last successful device contact.
- Sync status: oldest pending screenshot timestamp and pending count.
- Command status: queued, acknowledged, expired, failed.
- Backup status: most recent successful backup time.

Avoid collecting high-frequency server telemetry unless troubleshooting requires it. Basic host metrics can be sampled at a low frequency.
