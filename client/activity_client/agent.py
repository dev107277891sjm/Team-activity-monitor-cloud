import logging
import time
from pathlib import Path
from activity_client import __version__
from activity_client.capture import capture_composite
from activity_client.config import load_config
from activity_client.db import init_db, connect, add_event, get_state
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


def main() -> None:
    config = load_config()
    init_db()
    add_event("capture_agent_started", {"version": __version__})
    log.info("Capture agent started")
    interval = max(10, int(config.get("capture_interval_seconds", 20)))
    while True:
        started = time.monotonic()
        try:
            enabled = get_state("capture_enabled", "1") == "1"
            if enabled and not workstation_locked():
                limit = int(config.get("spool_limit_gb", 20)) * 1024**3
                if spool_bytes() >= limit:
                    add_event("local_spool_limit_reached", {"limit_gb": config.get("spool_limit_gb", 20)})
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
            try:
                sync_once()
            except Exception as exc:
                log.warning("Sync attempt failed: %s", exc)
        except Exception as exc:
            log.exception("Capture cycle failed: %s", exc)
            add_event("capture_error", {"message": str(exc)[:300]})
        elapsed = time.monotonic() - started
        time.sleep(max(1, interval - elapsed))


if __name__ == "__main__":
    main()
