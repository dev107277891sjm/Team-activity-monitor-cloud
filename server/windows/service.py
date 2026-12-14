import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import servicemanager
import win32service
import win32serviceutil
import uvicorn


class TeamActivityMonitorServerService(win32serviceutil.ServiceFramework):
    _svc_name_ = "TeamActivityMonitorServer"
    _svc_display_name_ = "Team Activity Monitor Server"
    _svc_description_ = "Private FastAPI dashboard and PostgreSQL screenshot receiver."

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        server = getattr(self, "server", None)
        if server is not None:
            server.should_exit = True

    def SvcDoRun(self):
        server_root = Path(__file__).resolve().parents[1]
        data_root = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "TeamActivityMonitor" / "server"
        os.environ["TEAM_ACTIVITY_ENV_FILE"] = str(data_root / ".env")
        os.chdir(server_root)
        if str(server_root) not in sys.path:
            sys.path.insert(0, str(server_root))
        data_root.mkdir(parents=True, exist_ok=True)
        log_dir = data_root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_dir / "server.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
        )
        logging.basicConfig(
            level=logging.INFO,
            handlers=[handler],
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        try:
            from app.config import settings
            from app.main import app

            config = uvicorn.Config(
                app,
                host=settings.server_host,
                port=settings.server_port,
                workers=1,
                log_config=None,
                access_log=False,
                proxy_headers=True,
                forwarded_allow_ips="127.0.0.1",
            )
            self.server = uvicorn.Server(config)
            servicemanager.LogInfoMsg("Team Activity Monitor Server is starting.")
            self.server.run()
        except Exception:
            logging.exception("Team Activity Monitor Server failed.")
            servicemanager.LogErrorMsg("Team Activity Monitor Server stopped unexpectedly.")
            raise


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(TeamActivityMonitorServerService)
