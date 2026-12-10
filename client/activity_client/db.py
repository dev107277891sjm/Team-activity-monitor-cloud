import json
import sqlite3
from datetime import datetime, timezone
from activity_client.paths import database_path


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(database_path(), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS screenshot_queue (
          id TEXT PRIMARY KEY, captured_at TEXT NOT NULL, original_path TEXT NOT NULL,
          thumbnail_path TEXT NOT NULL, sha256 TEXT NOT NULL, thumbnail_sha256 TEXT NOT NULL,
          file_size INTEGER NOT NULL, thumbnail_size INTEGER NOT NULL,
          width INTEGER NOT NULL, height INTEGER NOT NULL, monitor_layout TEXT NOT NULL,
          content_type TEXT NOT NULL, thumbnail_content_type TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
          next_retry_at TEXT, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_queue_status_time ON screenshot_queue(status, captured_at);
        CREATE TABLE IF NOT EXISTS activity_events (
          id TEXT PRIMARY KEY, event_type TEXT NOT NULL, occurred_at TEXT NOT NULL,
          details TEXT NOT NULL DEFAULT '{}', uploaded INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS ix_events_uploaded ON activity_events(uploaded, occurred_at);
        CREATE TABLE IF NOT EXISTS client_state (
          key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS remote_commands (
          id TEXT PRIMARY KEY, command_type TEXT NOT NULL, payload TEXT NOT NULL,
          received_at TEXT NOT NULL, processed INTEGER NOT NULL DEFAULT 0
        );
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(screenshot_queue)")}
        if "next_retry_at" not in columns:
            db.execute("ALTER TABLE screenshot_queue ADD COLUMN next_retry_at TEXT")
        # Recover records interrupted while an upload was in progress.
        db.execute("UPDATE screenshot_queue SET status='retry_wait', next_retry_at=NULL WHERE status='uploading'")
        db.commit()


def add_event(
    event_type: str, details: dict | None = None, event_id: str | None = None,
    occurred_at: datetime | None = None,
) -> str:
    import uuid
    event_id = event_id or str(uuid.uuid4())
    now = (occurred_at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            "INSERT OR IGNORE INTO activity_events(id,event_type,occurred_at,details) VALUES(?,?,?,?)",
            (event_id, event_type, now, json.dumps(details or {})),
        )
        db.commit()
    return event_id


def get_state(key: str, default: str = "") -> str:
    with connect() as db:
        row = db.execute("SELECT value FROM client_state WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(key: str, value: str) -> None:
    with connect() as db:
        db.execute("INSERT INTO client_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, value))
        db.commit()

def wake_pending_uploads() -> None:
    with connect() as db:
        db.execute(
            "UPDATE screenshot_queue SET next_retry_at=NULL WHERE status='retry_wait'"
        )
        db.commit()
