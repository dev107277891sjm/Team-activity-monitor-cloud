import logging
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

if os.name == "nt":
    import httpx
    import psutil
    import win32event
    import win32service
    import win32serviceutil
    import win32timezone
    from activity_client.config import load_config
    from activity_client.db import init_db, get_state, set_state, add_event

    log_dir = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "TeamActivityMonitor" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=str(log_dir / "service.log"), level=logging.INFO)
    log = logging.getLogger("activity-service")

    class TeamActivityMonitorService(win32serviceutil.ServiceFramework):
        _svc_name_ = "TeamActivityMonitor"
        _svc_display_name_ = "Team Activity Monitor Supervisor"
        _svc_description_ = "Supervises the visible Team Activity Monitor desktop agent."

        def __init__(self, args):
            super().__init__(args)
            self.stop_event = win32event.CreateEvent(None, 0, 0, None)
            self.running = True

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            self.running = False
            win32event.SetEvent(self.stop_event)

        def SvcDoRun(self):
            self.main()

        def _run_agent_task(self, restart=False):
            if restart:
                subprocess.run(
                    ["schtasks.exe", "/End", "/TN", "TeamActivityMonitorAgent"],
                    capture_output=True, text=True, timeout=15,
                )
            result = subprocess.run(
                ["schtasks.exe", "/Run", "/TN", "TeamActivityMonitorAgent"],
                capture_output=True, text=True, timeout=20,
            )
            if result.returncode == 0:
                log.info("Requested interactive agent task start")
            else:
                log.info("Agent task start deferred: %s", (result.stderr or result.stdout)[:300])

        def _run_tray_task(self, restart=False):
            if restart:
                subprocess.run(
                    ["schtasks.exe", "/End", "/TN", "TeamActivityMonitorTray"],
                    capture_output=True, text=True, timeout=15,
                )
            result = subprocess.run(
                ["schtasks.exe", "/Run", "/TN", "TeamActivityMonitorTray"],
                capture_output=True, text=True, timeout=20,
            )
            if result.returncode != 0:
                log.info("Tray task start deferred: %s", (result.stderr or result.stdout)[:300])

        def _ensure_tray(self):
            if self._active_console_session() is None:
                return
            heartbeat = get_state("tray_heartbeat", "")
            stale = True
            if heartbeat:
                try:
                    stamp = datetime.fromisoformat(heartbeat)
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                    stale = (datetime.now(timezone.utc) - stamp).total_seconds() > 90
                except ValueError:
                    stale = True
            if stale:
                self._run_tray_task(restart=True)

        def _active_console_session(self):
            import ctypes
            session_id = ctypes.windll.kernel32.WTSGetActiveConsoleSessionId()
            return None if session_id == 0xFFFFFFFF else str(session_id)

        def _ensure_agent(self):
            if self._active_console_session() is None:
                return
            if (get_state("capture_enabled", "1") != "1"
                    or get_state("remote_capture_enabled", "1") != "1"):
                return
            heartbeat = get_state("agent_heartbeat", "")
            stale = True
            if heartbeat:
                try:
                    stamp = datetime.fromisoformat(heartbeat)
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                    stale = (datetime.now(timezone.utc) - stamp).total_seconds() > 90
                except ValueError:
                    stale = True
            if stale:
                self._run_agent_task(restart=True)

        def _poll_commands(self, config):
            base = config["api_base_url"].rstrip("/")
            headers = {"Authorization": f"Bearer {config['device_token']}"}
            try:
                with httpx.Client(timeout=15) as client:
                    heartbeat = client.post(
                        f"{base}/api/v1/devices/{config['device_id']}/heartbeat",
                        headers=headers,
                    )
                    if heartbeat.status_code == 401:
                        set_state("remote_capture_enabled", "0")
                        add_event("device_revoked", {"source": "server_authorization"})
                        log.error("Device authorization was rejected; remote capture has been disabled.")
                        return
                    if get_state("network_state", "unknown") != "online":
                        set_state("network_state", "online")
                        add_event("network_online", {"source": "cloud_heartbeat"})
                    if heartbeat.status_code == 401:
                        set_state("remote_capture_enabled", "0")
                        add_event("device_revoked", {"source": "server_authorization"})
                        log.error("Device authorization was rejected; remote capture has been disabled.")
                        return
                    heartbeat.raise_for_status()
                    remote_state = heartbeat.json().get("capture_enabled", True)
                    set_state("remote_capture_enabled", "1" if remote_state else "0")
                    response = client.get(
                        f"{base}/api/v1/devices/{config['device_id']}/commands/next",
                        headers=headers,
                    )
                    response.raise_for_status()
                    for command in response.json().get("commands", []):
                        status, message = self._apply_command(command["type"])
                        client.post(
                            f"{base}/api/v1/devices/commands/{command['id']}/acknowledge",
                            headers=headers, json={"status": status, "result": message},
                        ).raise_for_status()
            except Exception as exc:
                if get_state("network_state", "unknown") != "offline":
                    set_state("network_state", "offline")
                    add_event("network_offline", {"message": str(exc)[:160]})
                log.warning("Heartbeat/command poll failed: %s", exc)

        def _apply_command(self, command_type):
            if command_type in {"pause_capture", "stop_capture", "disable_client"}:
                set_state("remote_capture_enabled", "0")
                add_event("capture_paused", {"source": "remote_command", "command": command_type})
                return "completed", "Capture paused by dashboard command."
            if command_type in {"resume_capture", "enable_client"}:
                set_state("remote_capture_enabled", "1")
                add_event("capture_resumed", {"source": "remote_command", "command": command_type})
                self._run_agent_task()
                return "completed", "Capture enabled."
            if command_type == "restart_agent":
                self._run_agent_task(restart=True)
                add_event("capture_agent_restarted", {"source": "remote_command"})
                return "completed", "Agent restart requested."
            if command_type == "update_client":
                return "failed", "Signed update channel is not configured in this MVP build."
            return "failed", "Unsupported command."

        def main(self):
            init_db()
            config = load_config()
            boot_id = str(int(psutil.boot_time()))
            previous = get_state("boot_id", "")
            if previous != boot_id:
                add_event("system_boot", {"boot_id": boot_id})
                set_state("boot_id", boot_id)
            add_event("service_started", {"version": "0.1.0"})
            next_poll = 0.0
            next_agent_check = 0.0
            last_session = get_state("active_session_id", "")
            while self.running:
                active_session = self._active_console_session()
                if active_session is None and last_session:
                    add_event("user_logoff", {"session_id": last_session})
                    set_state("active_session_id", "")
                    last_session = ""
                elif active_session is not None and active_session != last_session:
                    add_event("user_logon", {"session_id": active_session})
                    set_state("active_session_id", active_session)
                    last_session = active_session
                now = time.monotonic()
                if now >= next_agent_check:
                    self._ensure_agent()
                    self._ensure_tray()
                    next_agent_check = now + 20
                if now >= next_poll:
                    self._poll_commands(config)
                    next_poll = now + max(30, int(config.get("heartbeat_interval_seconds", 45)))
                win32event.WaitForSingleObject(self.stop_event, 5000)
            add_event("service_stopped", {})

    def main():
        win32serviceutil.HandleCommandLine(TeamActivityMonitorService)
else:
    def main():
        raise SystemExit("The service supervisor is supported on Windows only.")


if __name__ == "__main__":
    main()
