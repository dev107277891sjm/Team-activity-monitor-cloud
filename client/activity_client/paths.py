import os
from pathlib import Path


def data_root() -> Path:
    if os.name == "nt":
        root = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "TeamActivityMonitor"
    else:
        root = Path.home() / ".team-activity-monitor"
    root.mkdir(parents=True, exist_ok=True)
    (root / "spool").mkdir(parents=True, exist_ok=True)
    (root / "logs").mkdir(parents=True, exist_ok=True)
    return root


def database_path() -> Path:
    return data_root() / "queue.sqlite3"


def config_path() -> Path:
    return data_root() / "client.json"
