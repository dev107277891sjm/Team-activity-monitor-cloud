# Security and Operations — Local Windows Server

## 1. Network boundary

- The FastAPI service binds to 127.0.0.1:8765.
- PostgreSQL listens on localhost only.
- Tailscale Serve proxies HTTPS from the private tailnet to the local API.
- The server, client, and remote viewing devices must be enrolled in the same tailnet.
- Do not configure router port forwarding, expose PostgreSQL, or enable Tailscale Funnel.
- The Tailscale tailnet access policy controls which devices/users can reach the dashboard.
- The dashboard still requires its own owner login; tailnet membership is not a replacement for application authentication.

## 2. Owner and dashboard security

- One owner account; no public registration.
- Create the owner through a controlled server-side bootstrap command.
- Use Argon2id password hashing.
- Use random server-side sessions with expiry.
- Set cookies Secure, HttpOnly, and SameSite.
- Enforce CSRF protection for state-changing browser requests.
- Rate-limit login attempts and log security events without passwords or tokens.
- Require owner authentication for all dashboard pages, screenshot metadata, original images, thumbnails, and downloads.
- Screenshot responses use Cache-Control private, no-store and X-Content-Type-Options nosniff.
- No unauthenticated password reset or public registration.

## 3. Database and screenshot security

- PostgreSQL is installed locally and is not reachable from other machines.
- The application uses a dedicated database role, not the postgres superuser.
- The connection string and application secret are stored in an ACL-restricted ProgramData environment file.
- PostgreSQL BYTEA is binary storage, not encryption. Enable BitLocker on the server data volume and any backup volume; restrict physical access to the server PC.
- Original screenshot bytes and thumbnails are stored as PostgreSQL BYTEA values.
- Device upload requests require a device bearer credential.
- Validate screenshot UUID, content type, declared size, exact body length, and SHA-256 before storing bytes.
- Finalize only after both image variants have been stored.
- The dashboard image endpoints require the owner's authenticated session.
- Metadata queries must select only metadata columns; do not fetch BYTEA fields for gallery/timeline listings.
- Avoid writing screenshot contents, credentials, tokens, or connection strings to logs.

## 4. Local client data protection

- Encrypt pending screenshot files at rest.
- Protect local encryption key material with Windows DPAPI.
- Restrict local data directory ACLs to the client service identity, SYSTEM, and administrators.
- Store only required metadata in SQLite.
- Remove local spool files only after server confirmation.
- Never delete an unacknowledged local screenshot because of cloud retention age.
- Keep local pause/resume visible in the tray.

## 5. Device identity and commands

- Issue a unique credential per Windows installation.
- Enroll with a short-lived, single-use pairing token.
- Support device revocation and credential rotation.
- Commands must be typed, schema-validated, device-scoped, expiring, idempotent, and audited.
- Do not implement arbitrary remote shell or Python execution.
- A full management-service stop cannot receive remote commands; dashboard Stop Capture must remain distinct from stopping the supervisor.
- Signed self-update stays disabled until release manifest signing, pinned public key, package verification, staging, health checks, and rollback are implemented.

## 6. Windows services and administrator control

- Server service uses normal Windows Service Control Manager automatic startup and recovery, depends on the PostgreSQL service, and uses machine-wide Python so LocalSystem can launch it.
- Client supervisor uses normal Windows service startup/recovery and starts the interactive capture agent after user sign-in.
- The client must not conceal itself, block Task Manager, tamper with security tools, or prevent an authorized local administrator from stopping or uninstalling it.
- Uninstall scripts preserve local queued screenshots and server database data by default.
- No service should capture a desktop from Session 0; capture belongs in the interactive user session.

## 7. Retention and PostgreSQL maintenance

- Retain live screenshot binaries, thumbnails, screenshot metadata, timeline events, commands, and operational audit records for 90 days.
- Run the retention script daily using Windows Task Scheduler.
- Use indexed date columns and bulk SQL deletes; do not load image blobs into Python during cleanup.
- PostgreSQL autovacuum reclaims deleted pages for reuse. It does not necessarily reduce the physical database file size immediately.
- Monitor database size, free disk, WAL growth, and free space before and after retention.
- Never run VACUUM FULL automatically during normal work; it can lock large tables and require extra disk space.

## 8. Backups and recovery

- Create daily PostgreSQL custom-format backups using pg_dump; validate the temporary archive with pg_restore before publishing it.
- Configure retention and backup tasks with StartWhenAvailable so a server PC that was powered off at the scheduled time catches up after boot.
- Retain a short rolling backup window (3 days by default) because each backup includes screenshot BYTEA payloads and may be large.
- Store backups on a separate physical drive or external destination. A backup on the same system disk is not protection against disk failure.
- Encrypt backup media and restrict its access.
- Test pg_restore onto a separate test instance before relying on backups.
- Document the backup retention period separately from the 90-day live-data retention policy; older screenshot content can remain in a retained backup until that backup expires.

## 9. Low-resource operation

- One Uvicorn worker.
- Small SQLAlchemy pool (3 connections plus up to 2 overflow).
- No Redis, Celery, Kubernetes, or Docker Desktop.
- No image decoding or resizing on the server.
- Gallery/timeline queries exclude BYTEA columns.
- One upload request at a time per client sync worker.
- Daily scheduled retention/backup jobs, not permanent polling loops.
- Rotate server logs and keep access logging disabled by default.
- Measure idle and peak CPU/RAM on the actual server PC before deciding if additional tuning is needed.

## 10. Windows 10 support and physical reliability

Windows 10 standard support ended on 14 October 2025. Use Windows 10 22H2 enrolled in eligible Extended Security Updates or upgrade the server PC to Windows 11. ESU provides critical/important security updates only and does not restore general support.

The server PC must remain powered on and awake. Prefer wired networking, a stable power supply/UPS, and a router DHCP reservation. Remote access is unavailable while the server PC is powered off or disconnected.

## 11. Health checks

- /healthz: process liveness.
- /readyz: PostgreSQL readiness.
- Device heartbeat: last successful client contact.
- Sync status: pending screenshot count and oldest queued capture.
- Retention: last successful cleanup and oldest live screenshot.
- Backup: most recent successful backup and target path.
- Host disk: free bytes and database data directory size.
