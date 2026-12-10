from datetime import datetime, timezone
import sqlite3
import pytest
from activity_client import db as local_db
from activity_client import agent as local_agent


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


def test_capture_loop_commits_record_and_removes_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    monkeypatch.setattr(local_agent, "data_root", lambda: tmp_path)
    monkeypatch.setattr(local_agent, "spool_bytes", lambda: 0)
    monkeypatch.setattr(local_agent, "workstation_locked", lambda: False)

    manifest = tmp_path / "spool" / "shot.manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    record = {
        "id": "capture-loop-test",
        "captured_at": "2026-12-10T12:00:00+00:00",
        "original_path": str(tmp_path / "spool" / "original.enc"),
        "thumbnail_path": str(tmp_path / "spool" / "thumbnail.enc"),
        "sha256": "a" * 64,
        "thumbnail_sha256": "b" * 64,
        "file_size": 100,
        "thumbnail_size": 50,
        "width": 1920,
        "height": 1080,
        "monitor_layout": "{}",
        "content_type": "image/webp",
        "thumbnail_content_type": "image/webp",
        "manifest_path": str(manifest),
    }
    monkeypatch.setattr(local_agent, "capture_composite", lambda: record)

    class StopCaptureLoop(Exception):
        pass

    def stop_after_one_cycle(_seconds):
        raise StopCaptureLoop()

    monkeypatch.setattr(local_agent.time, "sleep", stop_after_one_cycle)
    with pytest.raises(StopCaptureLoop):
        local_agent.capture_loop(interval=20, spool_limit=1024)

    assert not manifest.exists()
    with local_db.connect() as conn:
        row = conn.execute(
            "SELECT status,sha256 FROM screenshot_queue WHERE id=?",
            ("capture-loop-test",),
        ).fetchone()
    assert row["status"] == "pending"
    assert row["sha256"] == "a" * 64


def test_orphan_manifest_is_recovered_after_restart(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(local_db, "database_path", lambda: tmp_path / "queue.sqlite3")
    local_db.init_db()
    monkeypatch.setattr(local_agent, "data_root", lambda: tmp_path)
    spool = tmp_path / "spool"
    spool.mkdir()
    original = spool / "recovered.original.enc"
    thumbnail = spool / "recovered.thumb.enc"
    manifest = spool / "recovered.manifest.json"
    original.write_bytes(b"encrypted-original")
    thumbnail.write_bytes(b"encrypted-thumbnail")
    manifest.write_text(
        json.dumps({
            "id": "recovered-shot",
            "captured_at": "2026-12-10T12:00:00+00:00",
            "original_path": str(original),
            "thumbnail_path": str(thumbnail),
            "sha256": "c" * 64,
            "thumbnail_sha256": "d" * 64,
            "file_size": 100,
            "thumbnail_size": 50,
            "width": 1920,
            "height": 1080,
            "monitor_layout": "{}",
            "content_type": "image/webp",
            "thumbnail_content_type": "image/webp",
        }),
        encoding="utf-8",
    )

    local_agent.cleanup_orphan_spool()

    assert not manifest.exists()
    assert original.exists() and thumbnail.exists()
    with local_db.connect() as conn:
        row = conn.execute(
            "SELECT status FROM screenshot_queue WHERE id=?",
            ("recovered-shot",),
        ).fetchone()
    assert row["status"] == "pending"
