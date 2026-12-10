# Deployment

## Prerequisites

- Ubuntu LTS VPS with Docker Engine and Docker Compose plugin.
- A DNS name pointed at the VPS; TCP ports 80 and 443 reachable for Caddy certificate issuance.
- A private S3-compatible bucket and access key restricted to the bucket/prefixes used by this application.
- S3 endpoint reachable from both the VPS and the Windows PC for presigned uploads. The provider must support SigV4 presigned PUT, Content-MD5 upload validation, user metadata returned by HEAD, presigned GET, and object deletion.

## Configure

1. Copy this repository to /opt/team-activity-monitor-cloud.
2. Change to the deployment directory.
3. Copy .env.example to .env.
4. Set DOMAIN, a unique POSTGRES_PASSWORD, APP_SECRET_KEY (at least 32 random bytes), and the S3 endpoint/bucket/credentials.
5. Confirm the S3 bucket has public access disabled.
6. Apply s3-lifecycle.json to expire originals/ and thumbnails/ after 90 days. Enable the storage provider's default server-side encryption for the bucket.
7. Start the stack:

   docker compose up -d --build

8. Create the owner account:

   docker compose exec api python scripts/bootstrap_owner.py --email you@example.com\n\nThe command prompts for the password interactively.

9. Visit https://YOUR_DOMAIN/login and sign in.
10. Open Devices and create a one-time pairing token for the Windows client.

## Retention timer

S3 lifecycle rules expire original and thumbnail objects. A daily host timer deletes corresponding screenshot metadata, timeline events, and operational audit records from PostgreSQL.

Install the timer (adjust the WorkingDirectory in the service file if the repository path differs):

   sudo cp team-activity-retention.service /etc/systemd/system/
   sudo cp team-activity-retention.timer /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now team-activity-retention.timer

Check status:

   systemctl list-timers team-activity-retention.timer
   journalctl -u team-activity-retention.service

Run a one-time cleanup:

   docker compose run --rm --no-deps api python scripts/run_retention.py

## Backups

Back up PostgreSQL daily and test restore:

   docker compose exec -T postgres pg_dump -U activity activity > activity-$(date +%F).sql

Store backups securely. The included backup timer retains dumps for 30 days; a dump can contain metadata that has since aged out of the live database, so this backup window is separate from the 90-day live-data retention policy. Object storage screenshots are not included in PostgreSQL dumps.

## Important

This repository contains implementation scaffolding and requires environment-specific setup and testing. Do not expose the dashboard before setting a strong owner password, HTTPS, private object storage, and firewall rules.
