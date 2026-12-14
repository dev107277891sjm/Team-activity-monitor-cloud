# Windows Desktop Client

## Approved behavior

- Windows 10/11.
- One composite screenshot containing all connected monitors every 20 seconds.
- Capture only while a user is signed in and the workstation is unlocked.
- SQLite durable queue plus DPAPI-protected encrypted image spool.
- Upload original and thumbnail bytes directly to the private FastAPI server; the server stores them in PostgreSQL BYTEA columns.
- Oldest-first retry with exponential backoff after network connectivity returns.
- Capture and network synchronization run on separate threads so slow uploads do not block capture.
- Visible tray status and local pause/resume controls.
- Windows service supervisor starts at boot and supervises the interactive agent and tray.
- Interactive agent and tray start at user logon through standard Task Scheduler entries.
- Boot, user sign-in/sign-out, workstation lock/unlock and client lifecycle events are queued locally.

## Install from the combined package

1. On the server PC, install the server and configure private Tailscale Serve access.
2. On this client PC, install and sign in to Tailscale using the same tailnet.
3. Extract the complete Windows release ZIP.
4. Double-click windows-installer\Install-TeamActivityMonitor.cmd and choose Install client.
5. Generate a one-time pairing token in Dashboard > Devices.
6. Enter the server's Tailscale HTTPS URL, pairing token, and device name when the enrollment console opens.
7. Verify the device appears in Dashboard > Devices and the timeline shows boot, sign-in, agent start, lock/unlock and captures.

For a same-PC server/client setup, the enrollment URL can be http://127.0.0.1:8765. For a separate server PC, use the private HTTPS Tailscale Serve URL.

## Build

Use Windows 10/11 with Python 3.11+ and PowerShell:

1. Open PowerShell in the client directory.
2. Install dependencies with pip install -r requirements.txt.
3. Run .\build.ps1.
4. Confirm dist contains TeamActivityAgent.exe, TeamActivityService.exe, and TeamActivityEnroll.exe.
5. Test on a disposable Windows 10/11 VM before installing on your primary PC.

## Offline behavior

The client writes encrypted original and thumbnail files to ProgramData before any upload attempt. SQLite records the capture ID, timestamp, checksums, file sizes, monitor geometry and retry state. Pending items upload oldest-first when the server is reachable. Local files are removed only after the server confirms that both BYTEA values are stored and the screenshot is finalized.

If the local spool quota is reached, capture pauses and a local event is queued. Free disk space, then resume capture from the system tray.

## Uninstall

Run client/installer/uninstall.ps1 from an elevated PowerShell prompt. Local queued screenshots are preserved. After confirming synchronization and backup, remove ProgramData\TeamActivityMonitor separately if desired.

## Current limitations

The Update Client command is deliberately not enabled in the dashboard until a signed release manifest, pinned public key, package verification, staged installation and rollback workflow are complete. No arbitrary package or remote shell command is executed.
