from datetime import datetime, timezone
import sqlite3
from activity_client import db as local_db


def test_local_queue_schema_and_state(tmp_path, monkeypatch):
    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    local_db.set_state("capture_enabled", "0")
    assert local_db.get_state("capture_enabled") == "0"
    assert local_db.get_state("missing", "default") == "default"


def test_interrupted_upload_is_requeued_on_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    with local_db.connect() as conn:
        conn.execute(
            """INSERT INTO screenshot_queue
            (id,captured_at,original_path,thumbnail_path,sha256,thumbnail_sha256,
             file_size,thumbnail_size,width,height,monitor_layout,content_type,
             thumbnail_content_type,status,attempts,created_at)
            VALUES ('shot-1','2026-01-01T00:00:00+00:00','o.enc','t.enc','a','b',
                    10,5,100,100,'{}','image/webp','image/webp','uploading',1,
                    '2026-01-01T00:00:00+00:00')"""
        )
        conn.commit()
    local_db.init_db()
    with local_db.connect() as conn:
        row = conn.execute("SELECT status,next_retry_at FROM screenshot_queue WHERE id='shot-1'").fetchone()
    assert row["status"] == "retry_wait"
    assert row["next_retry_at"] is None


def test_events_are_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    event_id = "8a2b8d6c-3a83-4c49-a50e-9e9bcd2c47f8"
    local_db.add_event("system_boot", {"boot": 1}, event_id)
    local_db.add_event("system_boot", {"boot": 1}, event_id)
    with local_db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM activity_events").fetchone()["n"]
    assert count == 1


def test_network_recovery_wakes_retry_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    with local_db.connect() as conn:
        conn.execute(
            """INSERT INTO screenshot_queue
            (id,captured_at,original_path,thumbnail_path,sha256,thumbnail_sha256,
             file_size,thumbnail_size,width,height,monitor_layout,content_type,
             thumbnail_content_type,status,attempts,next_retry_at,created_at)
            VALUES ('shot-2','2026-01-01T00:00:00+00:00','o.enc','t.enc','a','b',
                    10,5,100,100,'{}','image/webp','image/webp','retry_wait',3,
                    '2099-01-01T00:00:00+00:00','2026-01-01T00:00:00+00:00')"""
        )
        conn.commit()
    local_db.wake_pending_uploads()
    with local_db.connect() as conn:
        row = conn.execute("SELECT next_retry_at FROM screenshot_queue WHERE id='shot-2'").fetchone()
    assert row["next_retry_at"] is None


def test_event_keeps_original_occurred_at(tmp_path, monkeypatch):
    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    original = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)
    local_db.add_event("system_boot", {"boot": True}, occurred_at=original)
    with local_db.connect() as conn:
        row = conn.execute("SELECT occurred_at FROM activity_events").fetchone()
    assert row["occurred_at"] == original.isoformat()
