# Security, Operations, and Resource Budget

## 1. Owner account and dashboard security

The first release has one private owner account. There is no public registration, no organization model, and no additional dashboard users.

- Create the owner account through a controlled server-side bootstrap command.
- Use Argon2id for password hashing.
- Use secure server-side sessions with random, high-entropy session identifiers.
- Set cookies as Secure, HttpOnly, and SameSite.
- Enforce CSRF protection on state-changing browser requests.
- Rate-limit login attempts and add progressive delays.
- Support session expiration and explicit logout.
- Add optional TOTP MFA after the core login flow is stable.
- Provide password recovery through a controlled server-side procedure; do not add an unauthenticated public account-reset flow.
- Never store plaintext passwords or session tokens in logs.
- Require authentication and owner authorization for every dashboard page, API request, screenshot, and download.

## 2. Device identity and enrollment

- Issue a unique credential per registered Windows installation.
- Enroll devices using a short-lived, single-use pairing token generated for the owner.
- Store Windows credentials using Windows Credential Manager or DPAPI-protected storage.
- Support server-side revocation and credential rotation.
- Scope device credentials to that device and its permitted API operations.
- Do not place cloud administrator credentials or S3 bucket secrets in the desktop package.
- Reject device API requests after revocation.

## 3. Screenshot and object-storage security

- Keep the S3-compatible bucket private with public access disabled.
- Store originals and thumbnails under separate object prefixes.
- Use short-lived, narrowly scoped presigned URLs for upload and download.
- Authorize every screenshot lookup against the authenticated owner and registered device.
- Do not place permanent object URLs in dashboard HTML, application logs, or event metadata.
- Keep object-storage credentials only on the server.
- Verify screenshot size, checksum, object key scope, and metadata at finalize time.
- Apply the 90-day retention policy to originals and thumbnails.
- Manual deletion removes both image variants and the associated database metadata.

## 4. Local data protection

- Encrypt pending screenshot files at rest.
- Protect local encryption key material with Windows DPAPI.
- Restrict local data directory ACLs to the service identity and authorized user.
- Store only required metadata in SQLite.
- Avoid logging image contents, credentials, tokens, or sensitive screenshot metadata.
- On successful server acknowledgement, remove the local spool copy according to local queue policy.
- Never delete an unacknowledged local screenshot solely because it is older than 90 days; cloud retention does not apply to unsynchronized local queue data.

## 5. Remote command and update security

- Commands must be typed, schema-validated, device-scoped, expiring, and idempotent.
- Keep an audit record for every command and acknowledgement.
- Reject unknown command types and unexpected parameters.
- Do not implement arbitrary shell or Python execution from the dashboard.
- Verify signed release manifests and package signatures before installation.
- Stage updates and perform a health check.
- Roll back automatically if the new agent fails to become healthy.
- Never accept an update package from an arbitrary URL supplied in a command payload.
- A full management-service stop cannot receive remote commands; dashboard controls must clearly distinguish stopping capture from stopping the supervisor.

## 6. Process lifecycle and local control

The Windows service supervisor uses normal Service Control Manager automatic startup and recovery features. It can recover the interactive agent after an unexpected crash or process termination.

The client must not conceal itself, block Task Manager, tamper with security tools, or prevent an authorized local administrator from stopping or uninstalling it. The tray UI can omit a casual Exit option, but local administrator control remains available.

The dashboard's **Stop Capture** action stops screenshot capture and the interactive agent while leaving the small supervisor service running for future remote commands. A stopped supervisor cannot receive remote commands; the dashboard must explain this distinction.

## 7. Timeline integrity and retention

- Store event time in UTC and retain source timezone/offset where useful for display.
- Store server receipt time separately.
- Generate boot events locally using a Windows boot-session identifier or boot time.
- Persist events before attempting upload.
- Upload event batches idempotently.
- Do not rely on a clean shutdown event; power loss and forced reboot can prevent it.
- The dashboard displays event time, not ingestion time, and can indicate delayed synchronization.
- Apply 90-day cloud retention to screenshots, thumbnails, screenshot metadata, activity timeline events, and command/operational audit history.
- Use S3 lifecycle rules to expire objects after 90 days.
- Use a daily lightweight database maintenance command to delete corresponding expired records.
- Retain owner account and device registration records until explicit deletion.
- Test object and metadata expiration together in staging.

## 8. Low-resource server profile

### Initial target

For a single owner and one or a few desktop devices:

- 1–2 vCPU VPS.
- 2 GB RAM as the initial planning target.
- Ubuntu LTS.
- One FastAPI/Uvicorn application process initially.
- PostgreSQL with a small bounded connection pool.
- External private S3-compatible image storage.
- Caddy for HTTPS and reverse proxy.
- Docker Compose with restart policies.
- A daily host systemd timer (or equivalent) for retention maintenance.

This is a starting estimate, not a performance guarantee. Measure actual idle, heartbeat, metadata-ingestion, and gallery-query workloads before sizing up.

### Keep server work small

- Desktop client performs lossless image encoding and thumbnail generation.
- Client uploads image data directly to object storage using short-lived presigned URLs.
- API validates metadata and writes a small database record.
- No image decoding or thumbnail generation on the API request path.
- Use indexed, paginated queries.
- Use bounded database connections and short request timeouts.
- Avoid Redis, Celery, Kubernetes, and a separate frontend service for the MVP.
- Use a lightweight heartbeat and command polling interval.
- Do not run a constant dashboard polling loop when the user is not viewing the page.
- Keep database maintenance and retention jobs bounded and scheduled, not continuously running.

## 9. Storage capacity planning

One composite screenshot every 20 seconds produces 180 screenshots/hour.

- 8 capture hours/day for 90 days: 129,600 screenshots per device.
- 24-hour capture for 90 days: 388,800 screenshots per device.

At an illustrative 500 KB average original size, this is approximately 64.8 GB for 8 capture hours/day or 194.4 GB for continuous capture, before thumbnails and provider overhead. The actual average depends on monitor count, resolution, desktop content, and lossless codec behavior. Benchmark representative multi-monitor images before committing to a storage budget.

## 10. Backups and operations

- Back up PostgreSQL daily and test restoration.
- Database dumps are retained for 30 days and can contain a prior recovery snapshot of metadata that has since expired from the live database; this is a separate disaster-recovery retention class.
- Apply a tested S3 lifecycle policy for 90-day original/thumbnail expiration.
- Configure cleanup of abandoned multipart uploads and temporary objects.
- Ensure manual deletion removes both original and thumbnail objects.
- Keep operational logs small and rotate them.
- Monitor disk usage, database size, object-storage usage, API errors, device last-seen, sync backlog, and last successful backup.
- Do not retain screenshot content in logs or backups beyond the intended retention policy without an explicit backup-expiration policy.
- Test retention and restore behavior in staging before production.

## 11. Operational health checks

- `/healthz`: process is responding.
- `/readyz`: database and required storage configuration are usable.
- Device heartbeat: last successful device contact.
- Sync status: oldest pending screenshot timestamp and pending count.
- Command status: queued, acknowledged, expired, failed.
- Retention status: last successful cleanup and oldest retained activity record.
- Backup status: most recent successful backup time.

Avoid collecting high-frequency server telemetry unless troubleshooting requires it. Basic host metrics can be sampled at a low frequency.
