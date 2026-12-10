import sys
import webbrowser
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QStyle
from PySide6.QtCore import QTimer
from datetime import datetime, timezone
from activity_client.config import load_config
from activity_client.db import init_db, get_state, set_state, connect


def pending_count() -> int:
    with connect() as db:
        row = db.execute("SELECT COUNT(*) AS n FROM screenshot_queue").fetchone()
    return int(row["n"])


def main():
    config = load_config()
    init_db()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    tray = QSystemTrayIcon(app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
    tray.setToolTip("Team Activity Monitor")
    menu = QMenu()
    status = QAction("Status: starting…", menu)
    status.setEnabled(False)
    menu.addAction(status)
    menu.addSeparator()
    open_dashboard = QAction("Open dashboard", menu)
    open_dashboard.triggered.connect(lambda: webbrowser.open(config["dashboard_url"]))
    menu.addAction(open_dashboard)
    pause = QAction("Pause capture", menu)
    resume = QAction("Resume capture", menu)
    pause.triggered.connect(lambda: set_state("capture_enabled", "0"))
    resume.triggered.connect(lambda: set_state("capture_enabled", "1"))
    menu.addAction(pause)
    menu.addAction(resume)
    menu.addSeparator()
    about = QAction("About", menu)
    about.triggered.connect(lambda: tray.showMessage(
        "Team Activity Monitor",
        "Visible desktop capture client. Manage capture and synchronization from this menu or the private dashboard.",
    ))
    menu.addAction(about)
    tray.setContextMenu(menu)
    tray.show()

    def refresh():
        set_state("tray_heartbeat", datetime.now(timezone.utc).isoformat())
        enabled = (
            get_state("capture_enabled", "1") == "1"
            and get_state("remote_capture_enabled", "1") == "1"
        )
        pending = pending_count()
        status.setText(f"Status: {'Capturing' if enabled else 'Paused'} · {pending} queued")
        tray.setToolTip(f"Team Activity Monitor — {'Capturing' if enabled else 'Paused'} · {pending} queued")
        pause.setEnabled(enabled)
        resume.setEnabled(not enabled)

    last_network_state = {"value": None}

    def refresh():
        network = get_state("network_state", "unknown")
        if network != last_network_state["value"]:
            if network == "offline":
                tray.showMessage("Connection unavailable", "Screenshots are being saved locally until the cloud connection returns.")
            elif network == "online" and last_network_state["value"] == "offline":
                tray.showMessage("Connection restored", "Pending screenshots will synchronize automatically.")
            last_network_state["value"] = network
        enabled = (
            get_state("capture_enabled", "1") == "1"
            and get_state("remote_capture_enabled", "1") == "1"
        )
        pending = pending_count()
        status.setText(f"Status: {'Capturing' if enabled else 'Paused'} · {network.title()} · {pending} queued")
        tray.setToolTip(f"Team Activity Monitor — {'Capturing' if enabled else 'Paused'} · {network.title()} · {pending} queued")
        pause.setEnabled(enabled)
        resume.setEnabled(not enabled)

    timer = QTimer()
    timer.timeout.connect(refresh)
    timer.start(5000)
    refresh()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
