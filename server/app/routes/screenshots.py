import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.db import get_db
from app.models import Device, Screenshot, AuditEvent
from app.schemas import PrepareUploadRequest, FinalizeRequest
from app.security import current_device, current_owner

router = APIRouter(prefix="/screenshots", tags=["screenshots"])
ALLOWED_IMAGE_TYPES = {"image/webp", "image/png"}


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@router.post("/prepare-upload")
async def prepare_upload(
    payload: PrepareUploadRequest,
    device: Device = Depends(current_device),
    db: AsyncSession = Depends(get_db),
):
    if payload.file_size > settings.max_screenshot_bytes or payload.thumbnail_size > 5_000_000:
        raise HTTPException(status_code=413, detail="Image exceeds configured size limit")
    if payload.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported original image type")
    if payload.thumbnail_content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported thumbnail type")
    try:
        screenshot_id = str(uuid.UUID(payload.screenshot_id))
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid screenshot UUID")

    row = await db.get(Screenshot, screenshot_id)
    # A pause blocks new captures but must not strand screenshots queued before the pause.
    if not device.capture_enabled and row is None:
        raise HTTPException(status_code=403, detail="Screenshot capture is disabled for this device")
    if row:
        if (
            row.device_id != device.id
            or row.sha256 != payload.sha256
            or row.thumbnail_sha256 != payload.thumbnail_sha256
            or row.file_size != payload.file_size
            or row.thumbnail_size != payload.thumbnail_size
        ):
            raise HTTPException(status_code=409, detail="Screenshot ID conflict")
    else:
        row = Screenshot(
            id=screenshot_id,
            device_id=device.id,
            captured_at=aware(payload.captured_at),
            sha256=payload.sha256.lower(),
            thumbnail_sha256=payload.thumbnail_sha256.lower(),
            file_size=payload.file_size,
            thumbnail_size=payload.thumbnail_size,
            width=payload.width,
            height=payload.height,
            monitor_layout=payload.monitor_layout,
            content_type=payload.content_type,
            thumbnail_content_type=payload.thumbnail_content_type,
            status="pending",
        )
        db.add(row)
        await db.commit()

    return {
        "screenshot_id": screenshot_id,
        "already_available": row.status == "available"
        and row.image_data is not None
        and row.thumbnail_data is not None,
        "original_upload_url": f"/api/v1/screenshots/{screenshot_id}/original",
        "thumbnail_upload_url": f"/api/v1/screenshots/{screenshot_id}/thumbnail",
    }


@router.put("/{screenshot_id}/{variant}")
async def upload_image(
    screenshot_id: str,
    variant: str,
    request: Request,
    device: Device = Depends(current_device),
    db: AsyncSession = Depends(get_db),
):
    if variant not in {"original", "thumbnail"}:
        raise HTTPException(status_code=404, detail="Unknown screenshot image variant")
    row = await db.get(Screenshot, screenshot_id)
    if not row or row.device_id != device.id:
        raise HTTPException(status_code=404, detail="Screenshot upload was not prepared")
    if not device.capture_enabled and row.status == "pending":
        # Existing pending queue items remain uploadable after a remote pause.
        pass

    if variant == "original":
        expected_size = row.file_size
        expected_hash = row.sha256
        expected_type = row.content_type
        maximum_size = settings.max_screenshot_bytes
    else:
        expected_size = row.thumbnail_size
        expected_hash = row.thumbnail_sha256
        expected_type = row.thumbnail_content_type
        maximum_size = 5_000_000

    request_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if request_type != expected_type:
        raise HTTPException(status_code=415, detail="Image content type does not match prepared metadata")
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) != expected_size:
                raise HTTPException(status_code=400, detail="Image length does not match prepared metadata")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header")

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > min(expected_size, maximum_size):
            raise HTTPException(status_code=413, detail="Image exceeds prepared size")
    if len(body) != expected_size:
        raise HTTPException(status_code=400, detail="Image length does not match prepared metadata")
    actual_hash = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(actual_hash, expected_hash.lower()):
        raise HTTPException(status_code=409, detail="Image checksum does not match prepared metadata")

    if variant == "original":
        row.image_data = bytes(body)
    else:
        row.thumbnail_data = bytes(body)
    await db.commit()
    return {"ok": True, "screenshot_id": screenshot_id, "variant": variant, "sha256": actual_hash}


@router.post("/{screenshot_id}/finalize")
async def finalize(
    screenshot_id: str,
    payload: FinalizeRequest,
    device: Device = Depends(current_device),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(Screenshot, screenshot_id)
    if not row or row.device_id != device.id:
        raise HTTPException(status_code=404)
    if row.sha256 != payload.sha256.lower() or row.thumbnail_sha256 != payload.thumbnail_sha256.lower():
        raise HTTPException(status_code=409, detail="Checksum does not match prepared upload")
    if row.image_data is None or row.thumbnail_data is None:
        raise HTTPException(status_code=409, detail="Both image variants must be uploaded before finalize")
    if len(row.image_data) != row.file_size or len(row.thumbnail_data) != row.thumbnail_size:
        raise HTTPException(status_code=409, detail="Stored image size does not match prepared metadata")
    if not hmac.compare_digest(hashlib.sha256(row.image_data).hexdigest(), row.sha256):
        raise HTTPException(status_code=409, detail="Stored original image checksum mismatch")
    if not hmac.compare_digest(hashlib.sha256(row.thumbnail_data).hexdigest(), row.thumbnail_sha256):
        raise HTTPException(status_code=409, detail="Stored thumbnail checksum mismatch")
    row.status = "available"
    row.uploaded_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True, "screenshot_id": row.id, "sha256": row.sha256}


@router.get("")
async def list_screenshots(
    limit: int = 60,
    offset: int = 0,
    owner=Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)
    rows = (await db.execute(
        select(
            Screenshot.id, Screenshot.device_id, Screenshot.captured_at,
            Screenshot.width, Screenshot.height, Screenshot.file_size,
        )
        .where(Screenshot.status == "available")
        .order_by(desc(Screenshot.captured_at))
        .offset(offset)
        .limit(limit)
    )).all()
    return {"items": [{
        "id": row.id,
        "device_id": row.device_id,
        "captured_at": row.captured_at.isoformat(),
        "width": row.width,
        "height": row.height,
        "file_size": row.file_size,
        "thumbnail_url": f"/api/v1/screenshots/{row.id}/thumbnail",
        "image_url": f"/api/v1/screenshots/{row.id}/image",
    } for row in rows]}


async def _image_response(
    screenshot_id: str,
    variant: str,
    owner,
    db: AsyncSession,
) -> Response:
    row = await db.get(Screenshot, screenshot_id)
    if not row or row.status != "available":
        raise HTTPException(status_code=404)
    if variant == "original":
        data, content_type, checksum = row.image_data, row.content_type, row.sha256
    else:
        data, content_type, checksum = row.thumbnail_data, row.thumbnail_content_type, row.thumbnail_sha256
    if data is None:
        raise HTTPException(status_code=404, detail="Image data is unavailable")
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "ETag": f'"{checksum}"',
            "Content-Disposition": "inline",
        },
    )


@router.get("/{screenshot_id}/image")
async def get_original_image(
    screenshot_id: str,
    owner=Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    return await _image_response(screenshot_id, "original", owner, db)


@router.get("/{screenshot_id}/thumbnail")
async def get_thumbnail_image(
    screenshot_id: str,
    owner=Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    return await _image_response(screenshot_id, "thumbnail", owner, db)


@router.delete("/{screenshot_id}")
async def delete_screenshot(
    screenshot_id: str,
    owner=Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(Screenshot, screenshot_id)
    if not row:
        raise HTTPException(status_code=404)
    db.add(AuditEvent(id=str(uuid.uuid4()), action="screenshot_deleted", target_id=screenshot_id))
    await db.delete(row)
    await db.commit()
    return {"ok": True}
