import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx
from activity_client.config import load_config
from activity_client.db import connect, add_event
from activity_client.crypto import load_or_create_fernet_key, decrypt_bytes
from activity_client.paths import data_root


def headers(config: dict) -> dict:
    return {"Authorization": f"Bearer {config['device_token']}"}


def sync_once() -> int:
    config = load_config()
    uploaded = 0
    key = load_or_create_fernet_key(data_root() / "spool.key.dpapi")
    now = datetime.now(timezone.utc).isoformat()
    with httpx.Client(timeout=httpx.Timeout(45, connect=10)) as client:
        with connect() as db:
            rows = db.execute(
                """SELECT * FROM screenshot_queue
                   WHERE status IN ('pending','retry_wait')
                     AND (next_retry_at IS NULL OR next_retry_at <= ?)
                   ORDER BY captured_at LIMIT 25""",
                (now,),
            ).fetchall()
        for row in rows:
            attempt = int(row["attempts"]) + 1
            try:
                with connect() as db:
                    db.execute(
                        "UPDATE screenshot_queue SET status='uploading',attempts=? WHERE id=?",
                        (attempt, row["id"]),
                    )
                    db.commit()
                original = decrypt_bytes(Path(row["original_path"]).read_bytes(), key)
                thumbnail = decrypt_bytes(Path(row["thumbnail_path"]).read_bytes(), key)
                payload = {
                    "screenshot_id": row["id"], "captured_at": row["captured_at"],
                    "sha256": row["sha256"], "thumbnail_sha256": row["thumbnail_sha256"],
                    "content_md5": base64.b64encode(hashlib.md5(original, usedforsecurity=False).digest()).decode("ascii"),
                    "thumbnail_content_md5": base64.b64encode(hashlib.md5(thumbnail, usedforsecurity=False).digest()).decode("ascii"),
                    "file_size": row["file_size"], "thumbnail_size": row["thumbnail_size"],
                    "width": row["width"], "height": row["height"],
                    "monitor_layout": json.loads(row["monitor_layout"]),
                    "content_type": row["content_type"],
                    "thumbnail_content_type": row["thumbnail_content_type"],
                }
                prepared = client.post(
                    config["api_base_url"] + "/api/v1/screenshots/prepare-upload",
                    headers=headers(config), json=payload,
                )
                prepared.raise_for_status()
                targets = prepared.json()
                client.put(
                    targets["original_upload_url"], content=original,
                    headers={"Content-Type": row["content_type"], "x-amz-meta-sha256": row["sha256"],
                             "Content-MD5": payload["content_md5"]},
                    timeout=httpx.Timeout(600, connect=10),
                ).raise_for_status()
                client.put(
                    targets["thumbnail_upload_url"], content=thumbnail,
                    headers={"Content-Type": row["thumbnail_content_type"],
                             "x-amz-meta-sha256": row["thumbnail_sha256"],
                             "Content-MD5": payload["thumbnail_content_md5"]},
                    timeout=httpx.Timeout(600, connect=10),
                ).raise_for_status()
                finalized = client.post(
                    config["api_base_url"] + f"/api/v1/screenshots/{row['id']}/finalize",
                    headers=headers(config),
                    json={"sha256": row["sha256"], "thumbnail_sha256": row["thumbnail_sha256"]},
                )
                finalized.raise_for_status()
                with connect() as db:
                    db.execute("DELETE FROM screenshot_queue WHERE id=?", (row["id"],))
                    db.commit()
                Path(row["original_path"]).unlink(missing_ok=True)
                Path(row["thumbnail_path"]).unlink(missing_ok=True)
                add_event("screenshot_uploaded", {"screenshot_id": row["id"]})
                uploaded += 1
            except Exception as exc:
                delay = [5, 10, 30, 60, 300, 900][min(attempt - 1, 5)]
                retry_at = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
                with connect() as db:
                    db.execute(
                        "UPDATE screenshot_queue SET status='retry_wait',next_retry_at=? WHERE id=?",
                        (retry_at, row["id"]),
                    )
                    db.commit()
                add_event("screenshot_upload_retry", {"screenshot_id": row["id"], "attempt": attempt,
                                                       "retry_after_seconds": delay, "error": str(exc)[:160]})
                continue

        with connect() as db:
            events = db.execute(
                "SELECT * FROM activity_events WHERE uploaded=0 ORDER BY occurred_at LIMIT 200"
            ).fetchall()
        if events:
            body = {"events": [{
                "id": e["id"], "event_type": e["event_type"],
                "occurred_at": e["occurred_at"], "details": json.loads(e["details"]),
            } for e in events]}
            try:
                response = client.post(
                    config["api_base_url"] + f"/api/v1/devices/{config['device_id']}/events",
                    headers=headers(config), json=body,
                )
                response.raise_for_status()
                with connect() as db:
                    db.executemany("UPDATE activity_events SET uploaded=1 WHERE id=?",
                                   [(e["id"],) for e in events])
                    db.commit()
            except Exception:
                pass
    cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    with connect() as db:
        db.execute("DELETE FROM activity_events WHERE uploaded=1 AND occurred_at < ?", (cutoff,))
        db.commit()
    return uploaded
