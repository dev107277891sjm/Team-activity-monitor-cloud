import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select, desc, func, update, delete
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

    existing = (await db.execute(
        select(
            Screenshot.device_id, Screenshot.sha256, Screenshot.thumbnail_sha256,
            Screenshot.file_size, Screenshot.thumbnail_size, Screenshot.status,
            Screenshot.content_type, Screenshot.thumbnail_content_type,
            Screenshot.width, Screenshot.height,
            Screenshot.image_data.is_not(None), Screenshot.thumbnail_data.is_not(None),
        ).where(Screenshot.id == screenshot_id)
    )).first()
    # A pause blocks new captures but must not strand screenshots queued before the pause.
    if not device.capture_enabled and existing is None:
        raise HTTPException(status_code=403, detail="Screenshot capture is disabled for this device")
    if existing:
        if (
            existing.device_id != device.id
            or existing.sha256 != payload.sha256.lower()
            or existing.thumbnail_sha256 != payload.thumbnail_sha256.lower()
            or existing.file_size != payload.file_size
            or existing.thumbnail_size != payload.thumbnail_size
            or existing.content_type != payload.content_type
            or existing.thumbnail_content_type != payload.thumbnail_content_type
            or existing.width != payload.width
            or existing.height != payload.height
        ):
            raise HTTPException(status_code=409, detail="Screenshot ID conflict")
        already_available = existing.status == "available" and existing[10] and existing[11]
    else:
        db.add(Screenshot(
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
        ))
        await db.commit()
        already_available = False

    return {
        "screenshot_id": screenshot_id,
        "already_available": already_available,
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
    row = (await db.execute(
        select(
            Screenshot.device_id, Screenshot.file_size, Screenshot.thumbnail_size,
            Screenshot.sha256, Screenshot.thumbnail_sha256,
            Screenshot.content_type, Screenshot.thumbnail_content_type,
        ).where(Screenshot.id == screenshot_id)
    )).first()
    if not row or row.device_id != device.id:
        raise HTTPException(status_code=404, detail="Screenshot upload was not prepared")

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
        if len(body) + len(chunk) > min(expected_size, maximum_size):
            raise HTTPException(status_code=413, detail="Image exceeds prepared size")
        body.extend(chunk)
    if len(body) != expected_size:
        raise HTTPException(status_code=400, detail="Image length does not match prepared metadata")
    actual_hash = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(actual_hash, expected_hash.lower()):
        raise HTTPException(status_code=409, detail="Image checksum does not match prepared metadata")

    column = Screenshot.image_data if variant == "original" else Screenshot.thumbnail_data
    await db.execute(
        update(Screenshot).where(Screenshot.id == screenshot_id).values({column.key: bytes(body)})
    )
    await db.commit()
    return {"ok": True, "screenshot_id": screenshot_id, "variant": variant, "sha256": actual_hash}


@router.post("/{screenshot_id}/finalize")
async def finalize(
    screenshot_id: str,
    payload: FinalizeRequest,
    device: Device = Depends(current_device),
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(
            Screenshot.device_id, Screenshot.sha256, Screenshot.thumbnail_sha256,
            Screenshot.file_size, Screenshot.thumbnail_size,
            Screenshot.image_data.is_not(None), func.length(Screenshot.image_data),
            Screenshot.thumbnail_data.is_not(None), func.length(Screenshot.thumbnail_data),
        ).where(Screenshot.id == screenshot_id)
    )).first()
    if not row or row.device_id != device.id:
        raise HTTPException(status_code=404)
    if row.sha256 != payload.sha256.lower() or row.thumbnail_sha256 != payload.thumbnail_sha256.lower():
        raise HTTPException(status_code=409, detail="Checksum does not match prepared upload")
    if not row[5] or not row[7]:
        raise HTTPException(status_code=409, detail="Both image variants must be uploaded before finalize")
    if row[6] != row.file_size or row[8] != row.thumbnail_size:
        raise HTTPException(status_code=409, detail="Stored image size does not match prepared metadata")
    await db.execute(
        update(Screenshot).where(Screenshot.id == screenshot_id).values(
            status="available", uploaded_at=datetime.now(timezone.utc)
        )
    )
    await db.commit()
    return {"ok": True, "screenshot_id": screenshot_id, "sha256": row.sha256}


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
    if variant == "original":
        image_column = Screenshot.image_data
        content_type_column = Screenshot.content_type
        checksum_column = Screenshot.sha256
    else:
        image_column = Screenshot.thumbnail_data
        content_type_column = Screenshot.thumbnail_content_type
        checksum_column = Screenshot.thumbnail_sha256
    result = (await db.execute(
        select(image_column, content_type_column, checksum_column, Screenshot.status)
        .where(Screenshot.id == screenshot_id)
    )).first()
    if not result or result.status != "available" or result[0] is None:
        raise HTTPException(status_code=404, detail="Image data is unavailable")
    data, content_type, checksum = result[0], result[1], result[2]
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
    result = await db.execute(delete(Screenshot).where(Screenshot.id == screenshot_id))
    if not result.rowcount:
        raise HTTPException(status_code=404)
    db.add(AuditEvent(id=str(uuid.uuid4()), action="screenshot_deleted", target_id=screenshot_id))
    await db.commit()
    return {"ok": True}
