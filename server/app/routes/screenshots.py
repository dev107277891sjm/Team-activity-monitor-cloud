import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from app.config import settings
from app.db import get_db
from app.models import Device, Screenshot, AuditEvent
from app.schemas import PrepareUploadRequest, FinalizeRequest
from app.security import current_device, current_owner
from app.storage import get_storage

router = APIRouter(prefix="/screenshots", tags=["screenshots"])


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@router.post("/prepare-upload")
async def prepare_upload(payload: PrepareUploadRequest,
                         device: Device = Depends(current_device),
                         db: AsyncSession = Depends(get_db)):
    if payload.file_size > settings.max_screenshot_bytes or payload.thumbnail_size > 5_000_000:
        raise HTTPException(status_code=413, detail="Image exceeds configured size limit")
    if payload.content_type not in {"image/webp", "image/png"}:
        raise HTTPException(status_code=415, detail="Unsupported original image type")
    if payload.thumbnail_content_type not in {"image/webp", "image/png"}:
        raise HTTPException(status_code=415, detail="Unsupported thumbnail type")
    try:
        screenshot_id = str(uuid.UUID(payload.screenshot_id))
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid screenshot UUID")
    row = await db.get(Screenshot, screenshot_id)
    # A pause blocks new captures, but must not strand screenshots already
    # queued locally before the pause reached the device.
    if not device.capture_enabled and row is None:
        raise HTTPException(status_code=403, detail="Screenshot capture is disabled for this device")
    if row:
        if (row.device_id != device.id or row.sha256 != payload.sha256
                or row.thumbnail_sha256 != payload.thumbnail_sha256):
            raise HTTPException(status_code=409, detail="Screenshot ID conflict")
    else:
        captured = aware(payload.captured_at)
        suffix = "webp" if payload.content_type == "image/webp" else "png"
        thumb_suffix = "webp" if payload.thumbnail_content_type == "image/webp" else "png"
        prefix = captured.strftime("%Y/%m/%d")
        row = Screenshot(
            id=screenshot_id, device_id=device.id, captured_at=captured,
            original_key=f"originals/{device.id}/{prefix}/{screenshot_id}.{suffix}",
            thumbnail_key=f"thumbnails/{device.id}/{prefix}/{screenshot_id}.{thumb_suffix}",
            sha256=payload.sha256, thumbnail_sha256=payload.thumbnail_sha256,
            file_size=payload.file_size, thumbnail_size=payload.thumbnail_size,
            width=payload.width, height=payload.height,
            monitor_layout=payload.monitor_layout, status="pending",
        )
        db.add(row)
        await db.commit()
    storage = get_storage()
    return {
        "screenshot_id": screenshot_id,
        "original_upload_url": storage.presign_put(
            row.original_key, payload.content_type, row.sha256, payload.content_md5
        ),
        "thumbnail_upload_url": storage.presign_put(
            row.thumbnail_key, payload.thumbnail_content_type, row.thumbnail_sha256,
            payload.thumbnail_content_md5
        ),
        "expires_in": settings.presigned_url_ttl_seconds,
    }


@router.post("/{screenshot_id}/finalize")
async def finalize(screenshot_id: str, payload: FinalizeRequest,
                   device: Device = Depends(current_device),
                   db: AsyncSession = Depends(get_db)):
    row = await db.get(Screenshot, screenshot_id)
    if not row or row.device_id != device.id:
        raise HTTPException(status_code=404)
    if row.sha256 != payload.sha256 or row.thumbnail_sha256 != payload.thumbnail_sha256:
        raise HTTPException(status_code=409, detail="Checksum does not match prepared upload")
    storage = get_storage()
    try:
        original = await run_in_threadpool(storage.head, row.original_key)
        thumbnail = await run_in_threadpool(storage.head, row.thumbnail_key)
    except Exception as exc:
        raise HTTPException(status_code=409, detail="Both image objects must be uploaded before finalize") from exc
    if original.get("ContentLength") != row.file_size or thumbnail.get("ContentLength") != row.thumbnail_size:
        raise HTTPException(status_code=409, detail="Image size mismatch")
    if original.get("Metadata", {}).get("sha256") != row.sha256:
        raise HTTPException(status_code=409, detail="Original image checksum metadata mismatch")
    if thumbnail.get("Metadata", {}).get("sha256") != row.thumbnail_sha256:
        raise HTTPException(status_code=409, detail="Thumbnail checksum metadata mismatch")
    row.status = "available"
    row.uploaded_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True, "screenshot_id": row.id, "sha256": row.sha256}


@router.get("")
async def list_screenshots(
    limit: int = 60, offset: int = 0,
    owner=Depends(current_owner), db: AsyncSession = Depends(get_db),
):
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)
    rows = (await db.scalars(select(Screenshot).where(Screenshot.status == "available")
        .order_by(desc(Screenshot.captured_at)).offset(offset).limit(limit))).all()
    return {"items": [{
        "id": r.id, "device_id": r.device_id, "captured_at": r.captured_at.isoformat(),
        "width": r.width, "height": r.height, "file_size": r.file_size,
    } for r in rows]}


@router.get("/{screenshot_id}/image")
async def image_url(screenshot_id: str, owner=Depends(current_owner),
                    db: AsyncSession = Depends(get_db)):
    row = await db.get(Screenshot, screenshot_id)
    if not row or row.status != "available":
        raise HTTPException(status_code=404)
    return {"url": get_storage().presign_get(row.original_key),
            "expires_in": settings.presigned_url_ttl_seconds}


@router.delete("/{screenshot_id}")
async def delete_screenshot(screenshot_id: str, owner=Depends(current_owner),
                            db: AsyncSession = Depends(get_db)):
    row = await db.get(Screenshot, screenshot_id)
    if not row:
        raise HTTPException(status_code=404)
    storage = get_storage()
    await run_in_threadpool(storage.delete, row.original_key)
    await run_in_threadpool(storage.delete, row.thumbnail_key)
    db.add(AuditEvent(id=str(uuid.uuid4()), action="screenshot_deleted", target_id=screenshot_id))
    await db.delete(row)
    await db.commit()
    return {"ok": True}
