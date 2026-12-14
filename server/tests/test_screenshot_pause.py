import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models import Device, Screenshot, OwnerAccount, WebSession
from app.security import digest


@pytest.mark.asyncio
async def test_paused_device_can_finish_existing_upload_but_cannot_start_new_one(api_client):
    client, session_factory = api_client
    device_id = str(uuid.uuid4())
    screenshot_id = str(uuid.uuid4())
    device_token = "test-device-token"
    original = b"test-webp-original"
    thumbnail = b"test-webp-thumbnail"
    original_hash = hashlib.sha256(original).hexdigest()
    thumbnail_hash = hashlib.sha256(thumbnail).hexdigest()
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
            sha256=original_hash,
            thumbnail_sha256=thumbnail_hash,
            file_size=len(original),
            thumbnail_size=len(thumbnail),
            width=1920,
            height=1080,
            monitor_layout={},
            content_type="image/webp",
            thumbnail_content_type="image/webp",
            status="pending",
        ))
        await db.commit()

    headers = {"Authorization": f"Bearer {device_token}"}
    payload = {
        "screenshot_id": screenshot_id,
        "captured_at": captured_at.isoformat(),
        "sha256": original_hash,
        "thumbnail_sha256": thumbnail_hash,
        "file_size": len(original),
        "thumbnail_size": len(thumbnail),
        "width": 1920,
        "height": 1080,
        "monitor_layout": {},
        "content_type": "image/webp",
        "thumbnail_content_type": "image/webp",
    }

    prepared = await client.post(
        "/api/v1/screenshots/prepare-upload", headers=headers, json=payload
    )
    assert prepared.status_code == 200
    assert prepared.json()["original_upload_url"].endswith(f"/{screenshot_id}/original")

    original_upload = await client.put(
        f"/api/v1/screenshots/{screenshot_id}/original",
        headers={**headers, "Content-Type": "image/webp"},
        content=original,
    )
    assert original_upload.status_code == 200

    thumbnail_upload = await client.put(
        f"/api/v1/screenshots/{screenshot_id}/thumbnail",
        headers={**headers, "Content-Type": "image/webp"},
        content=thumbnail,
    )
    assert thumbnail_upload.status_code == 200

    finalized = await client.post(
        f"/api/v1/screenshots/{screenshot_id}/finalize",
        headers=headers,
        json={"sha256": original_hash, "thumbnail_sha256": thumbnail_hash},
    )
    assert finalized.status_code == 200

    async with session_factory() as db:
        stored = await db.get(Screenshot, screenshot_id)
        assert stored.status == "available"
        assert stored.image_data == original
        assert stored.thumbnail_data == thumbnail

    new_capture = dict(payload, screenshot_id=str(uuid.uuid4()))
    blocked = await client.post(
        "/api/v1/screenshots/prepare-upload", headers=headers, json=new_capture
    )
    assert blocked.status_code == 403


@pytest.mark.asyncio
async def test_upload_rejects_checksum_mismatch(api_client):
    client, session_factory = api_client
    device_id = str(uuid.uuid4())
    screenshot_id = str(uuid.uuid4())
    device_token = "another-device-token"
    expected = b"expected-image-data"

    async with session_factory() as db:
        db.add(Device(
            id=device_id,
            name="Checksum workstation",
            install_id="install-test-0002",
            token_hash=digest(device_token),
        ))
        db.add(Screenshot(
            id=screenshot_id,
            device_id=device_id,
            captured_at=datetime.now(timezone.utc),
            sha256=hashlib.sha256(expected).hexdigest(),
            thumbnail_sha256=hashlib.sha256(b"thumb").hexdigest(),
            file_size=len(expected),
            thumbnail_size=4,
            width=800,
            height=600,
            monitor_layout={},
            content_type="image/webp",
            thumbnail_content_type="image/webp",
            status="pending",
        ))
        await db.commit()

    response = await client.put(
        f"/api/v1/screenshots/{screenshot_id}/original",
        headers={"Authorization": f"Bearer {device_token}", "Content-Type": "image/webp"},
        content=b"tampered-image-data",
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_image_download_requires_owner_session(api_client):
    client, session_factory = api_client
    device_id = str(uuid.uuid4())
    screenshot_id = str(uuid.uuid4())
    image = b"private-image"
    thumb = b"private-thumb"
    raw_session = "private-test-session"

    async with session_factory() as db:
        db.add(Device(
            id=device_id,
            name="Private image workstation",
            install_id="install-test-0003",
            token_hash=digest("private-device-token"),
        ))
        db.add(Screenshot(
            id=screenshot_id,
            device_id=device_id,
            captured_at=datetime.now(timezone.utc),
            sha256=hashlib.sha256(image).hexdigest(),
            thumbnail_sha256=hashlib.sha256(thumb).hexdigest(),
            file_size=len(image),
            thumbnail_size=len(thumb),
            width=100,
            height=100,
            monitor_layout={},
            image_data=image,
            thumbnail_data=thumb,
            status="available",
        ))
        db.add(OwnerAccount(email="owner@test.local", password_hash="test-hash"))
        db.add(WebSession(
            token_hash=digest(raw_session),
            csrf_token="test-csrf",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        await db.commit()

    unauthorized = await client.get(f"/api/v1/screenshots/{screenshot_id}/image")
    assert unauthorized.status_code == 401

    client.cookies.set(settings.cookie_name, raw_session)
    authorized = await client.get(f"/api/v1/screenshots/{screenshot_id}/image")
    assert authorized.status_code == 200
    assert authorized.content == image
    assert authorized.headers["content-type"] == "image/webp"
    assert authorized.headers["cache-control"] == "private, no-store"
