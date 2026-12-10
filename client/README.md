# Windows Desktop Client

## Approved behavior

- Windows 10/11.
- One composite screenshot containing all connected monitors every 20 seconds.
- Capture only while a user is signed in and the workstation is unlocked.
- SQLite durable queue plus DPAPI-protected encrypted image spool.
- Direct uploads to private S3-compatible object storage using short-lived server-issued URLs.
- Oldest-first retry with exponential backoff after internet connectivity returns.
- Capture and network synchronization run on separate threads so slow uploads do not block capture.
- Visible tray status and local pause/resume controls.
- Windows service supervisor starts at boot and supervises the interactive agent and tray.
- Interactive agent and tray start at user logon through standard Task Scheduler entries.
- Boot, user sign-in/sign-out, workstation lock/unlock and client lifecycle events are queued locally.

## Build

Use Windows 10/11 with Python 3.11+ and PowerShell:

1. Open PowerShell in the client directory.
2. Create and activate a virtual environment.
3. Install dependencies with pip install -r requirements.txt.
4. Run .\build.ps1.
5. Confirm dist contains TeamActivityAgent.exe, TeamActivityService.exe, and TeamActivityEnroll.exe.
6. Test all executables in a disposable Windows 10/11 VM before installing on your primary PC.

The Windows Client Build GitHub Actions workflow also publishes an installable artifact. Extract the downloaded artifact ZIP as-is; it contains sibling dist/ and installer/ folders, README.md, BUILD-INFO.txt, and SHA256SUMS.txt. The installer expects this folder layout.

## Install

1. Deploy the cloud server and create the single owner account.
2. Sign in to the private dashboard and open Devices.
3. Generate a one-time pairing token (valid for 10 minutes).
4. Extract the downloaded Windows release artifact (or use the local client build directory) so that dist/ and installer/ are sibling folders.
5. Open PowerShell as Administrator in that extracted package root.
6. Execute .\\installer\\install.ps1.
7. The console enrollment app asks for the dashboard URL, pairing token, and device name.
8. Verify the device appears in Dashboard > Devices and the timeline shows boot, sign-in, agent start, lock/unlock and captures.

The installer registers a normal Windows service for boot-time supervision and per-user scheduled tasks for the interactive capture agent and tray. The local administrator can stop, disable, or uninstall the software through standard Windows controls.

## Offline behavior

The client writes encrypted original and thumbnail files to ProgramData before any upload attempt. SQLite records the capture ID, timestamp, checksums, file sizes, monitor geometry and retry state. Pending items upload oldest-first when the network is available. Local files are removed only after the server verifies both uploaded objects and acknowledges finalization.

If the local spool quota is reached, capture pauses and a local event is queued. Free disk space and resume capture from the tray or dashboard.

## Uninstall

Run installer/uninstall.ps1 from an elevated PowerShell prompt. Local queued screenshots are preserved. After confirming synchronization and backup, remove ProgramData\TeamActivityMonitor separately if desired.

## Current limitations

The Update Client command is deliberately not enabled in the dashboard until a signed release manifest, pinned public key, package verification, staged installation and rollback workflow are complete. No arbitrary package or remote shell command is executed.
