import logging
import os
import threading
import time
from datetime import datetime, timezone
from activity_client import __version__
from activity_client.capture import capture_composite
from activity_client.config import load_config
from activity_client.db import init_db, connect, add_event, get_state, set_state
from activity_client.lock_state import workstation_locked
from activity_client.paths import data_root
from activity_client.sync import sync_once

logging.basicConfig(
    filename=str(data_root() / "logs" / "agent.log"), level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("activity-agent")


def spool_bytes() -> int:
    return sum(p.stat().st_size for p in (data_root() / "spool").glob("*.enc"))


def cleanup_orphan_spool() -> None:
    with connect() as db:
        rows = db.execute("SELECT original_path,thumbnail_path FROM screenshot_queue").fetchall()
    referenced = {Path(row["original_path"]).resolve() for row in rows}
    referenced.update(Path(row["thumbnail_path"]).resolve() for row in rows)
    for path in (data_root() / "spool").glob("*.enc"):
        if path.resolve() not in referenced:
            path.unlink(missing_ok=True)


def capture_loop(interval: int, spool_limit: int) -> None:
    next_tick = time.monotonic()
    last_locked = None
    while True:
        started = time.monotonic()
        set_state("agent_heartbeat", datetime.now(timezone.utc).isoformat())
        try:
            locked = workstation_locked()
            if locked != last_locked:
                add_event("workstation_locked" if locked else "workstation_unlocked", {})
                last_locked = locked
            enabled = (
                get_state("capture_enabled", "1") == "1"
                and get_state("remote_capture_enabled", "1") == "1"
            )
            if enabled and not locked:
                if spool_bytes() >= spool_limit:
                    if get_state("capture_enabled", "1") == "1":
                        add_event("local_spool_limit_reached", {"limit_bytes": spool_limit})
                        set_state("capture_enabled", "0")
                else:
                    record = capture_composite()
                    with connect() as db:
                        db.execute(
                            """INSERT INTO screenshot_queue
                            (id,captured_at,original_path,thumbnail_path,sha256,thumbnail_sha256,
                             file_size,thumbnail_size,width,height,monitor_layout,content_type,
                             thumbnail_content_type,status,created_at)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?)""",
                            (record["id"], record["captured_at"], record["original_path"],
                             record["thumbnail_path"], record["sha256"], record["thumbnail_sha256"],
                             record["file_size"], record["thumbnail_size"], record["width"],
                             record["height"], record["monitor_layout"], record["content_type"],
                             record["thumbnail_content_type"], record["captured_at"]),
                        )
                        db.commit()
                    add_event("screenshot_captured", {"screenshot_id": record["id"]})
        except Exception as exc:
            log.exception("Capture cycle failed: %s", exc)
            add_event("capture_error", {"message": str(exc)[:300]})
        next_tick += interval
        remaining = next_tick - time.monotonic()
        if remaining <= 0:
            # Skip missed ticks instead of taking a burst of back-to-back screenshots.
            next_tick = time.monotonic() + interval
            remaining = interval
        time.sleep(max(0.5, remaining))


def sync_loop() -> None:
    while True:
        try:
            sync_once()
        except Exception as exc:
            log.warning("Sync attempt failed: %s", exc)
        time.sleep(5)


def main() -> None:
    config = load_config()
    init_db()
    cleanup_orphan_spool()
    add_event("capture_agent_started", {"version": __version__})
    log.info("Capture agent started")
    interval = max(10, int(config.get("capture_interval_seconds", 20)))
    spool_limit = int(config.get("spool_limit_gb", 20)) * 1024**3
    capture_thread = threading.Thread(
        target=capture_loop, args=(interval, spool_limit), name="capture-loop", daemon=True
    )
    sync_thread = threading.Thread(target=sync_loop, name="sync-loop", daemon=True)
    capture_thread.start()
    sync_thread.start()
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
