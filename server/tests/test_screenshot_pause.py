from datetime import datetime, timezone
import uuid
import pytest
from app.models import Device, Screenshot
from app.security import digest
from app.routes import screenshots as screenshot_routes


class FakeStorage:
    def presign_put(self, key, content_type, sha256, content_md5):
        return "https://storage.test/" + key


@pytest.mark.asyncio
async def test_paused_device_can_retry_existing_upload_but_not_start_new_one(api_client, monkeypatch):
    client, session_factory = api_client
    device_id = str(uuid.uuid4())
    screenshot_id = str(uuid.uuid4())
    device_token = "test-device-token"
    original_hash = "a" * 64
    thumbnail_hash = "b" * 64
    captured_at = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)

    async with session_factory() as db:
        db.add(Device(
            id=device_id,
            name="Test workstation",
            install_id="install-test-0001",
            token_hash=digest(device_token),
            capture_enabled=False,
        ))
        db.add(Screenshot(
            id=screenshot_id,
            device_id=device_id,
            captured_at=captured_at,
            original_key=f"originals/{device_id}/2026/12/10/{screenshot_id}.webp",
            thumbnail_key=f"thumbnails/{device_id}/2026/12/10/{screenshot_id}.webp",
            sha256=original_hash,
            thumbnail_sha256=thumbnail_hash,
            file_size=100,
            thumbnail_size=50,
            width=1920,
            height=1080,
            monitor_layout={},
            status="pending",
        ))
        await db.commit()

    monkeypatch.setattr(screenshot_routes, "get_storage", lambda: FakeStorage())
    headers = {"Authorization": f"Bearer {device_token}"}
    payload = {
        "screenshot_id": screenshot_id,
        "captured_at": captured_at.isoformat(),
        "sha256": original_hash,
        "thumbnail_sha256": thumbnail_hash,
        "content_md5": "AAAAAAAAAAAAAAAAAAAAAA==",
        "thumbnail_content_md5": "AAAAAAAAAAAAAAAAAAAAAA==",
        "file_size": 100,
        "thumbnail_size": 50,
        "width": 1920,
        "height": 1080,
        "monitor_layout": {},
        "content_type": "image/webp",
        "thumbnail_content_type": "image/webp",
    }

    retry = await client.post("/api/v1/screenshots/prepare-upload", headers=headers, json=payload)
    assert retry.status_code == 200
    assert retry.json()["screenshot_id"] == screenshot_id

    new_capture = dict(payload, screenshot_id=str(uuid.uuid4()))
    blocked = await client.post("/api/v1/screenshots/prepare-upload", headers=headers, json=new_capture)
    assert blocked.status_code == 403
