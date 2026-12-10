# Windows Desktop Client

## Approved behavior

- Windows 10/11.
- One composite screenshot containing all connected monitors every 20 seconds.
- Capture only while a user is signed in and the workstation is unlocked.
- SQLite durable queue plus DPAPI-protected encrypted image spool.
- Direct uploads to private S3-compatible object storage using short-lived server-issued URLs.
- Oldest-first retry after internet connectivity returns.
- Visible tray status and pause/resume controls.
- Windows service supervisor starts at boot and supervises the interactive agent.
- Interactive agent and tray start at user logon through standard Task Scheduler entries.

## Build

Use Windows 10/11 with Python 3.11+:

1. Create and activate a virtual environment.
2. Install the client requirements.
3. Build TeamActivityAgent from agent_entry.py using PyInstaller.
4. Build TeamActivityService from service_entry.py using PyInstaller.
5. Review and test both executables in a disposable Windows VM.

## Install

1. Configure the cloud server and create the single owner account.
2. Sign in to the private dashboard and generate a one-time device pairing token.
3. Run PowerShell as Administrator.
4. Execute installer/install.ps1 from the client directory.
5. Enter the dashboard URL and one-time pairing token when prompted.
6. Verify the device appears in Dashboard > Devices and the timeline shows system boot, user sign-in, agent start and captures.

The installer registers a normal Windows service and visible per-user logon tasks. The local administrator can stop or uninstall the software through standard Windows controls.

## Uninstall

Run installer/uninstall.ps1 from an elevated PowerShell prompt. Local queued screenshots are preserved; remove the ProgramData folder separately only after synchronization and backup.

## Current limitations

The update_client command intentionally reports failure until a signed release manifest, package-signing key, and verified rollback workflow are configured. Do not distribute unverified builds.
