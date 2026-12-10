import secrets
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import Device, DeviceEnrollmentToken, ActivityEvent
from app.schemas import EnrollRequest
from app.security import current_device, digest
from app.models import utcnow

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("/enroll")
async def enroll(payload: EnrollRequest, db: AsyncSession = Depends(get_db)):
    token_row = await db.scalar(select(DeviceEnrollmentToken).where(
        DeviceEnrollmentToken.token_hash == digest(payload.pairing_token)
    ))
    now = datetime.now(timezone.utc)
    expires = token_row.expires_at if token_row else now
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if not token_row or token_row.used_at is not None or expires <= now:
        raise HTTPException(status_code=401, detail="Pairing token is invalid or expired")
    existing = await db.scalar(select(Device).where(Device.install_id == payload.install_id))
    if existing:
        raise HTTPException(status_code=409, detail="This installation is already registered")
    raw_device_token = secrets.token_urlsafe(48)
    device = Device(
        id=str(uuid.uuid4()), name=payload.device_name, install_id=payload.install_id,
        os_version=payload.os_version, client_version=payload.client_version,
        token_hash=digest(raw_device_token), last_seen_at=now,
    )
    token_row.used_at = now
    db.add(device)
    db.add(ActivityEvent(
        id=str(uuid.uuid4()), device_id=device.id, event_type="device_enrolled",
        occurred_at=now, details={"device_name": device.name},
    ))
    await db.commit()
    return {"device_id": device.id, "device_token": raw_device_token}


@router.post("/{device_id}/heartbeat")
async def heartbeat(device_id: str, device: Device = Depends(current_device),
                    db: AsyncSession = Depends(get_db)):
    if device.id != device_id:
        raise HTTPException(status_code=403)
    device.last_seen_at = utcnow()
    await db.commit()
    return {"ok": True, "capture_enabled": device.capture_enabled}


@router.post("/{device_id}/events")
async def ingest_events(device_id: str, payload: dict,
                        device: Device = Depends(current_device),
                        db: AsyncSession = Depends(get_db)):
    if device.id != device_id:
        raise HTTPException(status_code=403)
    items = payload.get("events", [])
    if not isinstance(items, list) or len(items) > 500:
        raise HTTPException(status_code=422, detail="Invalid event batch")
    inserted = 0
    for item in items:
        try:
            event_id = str(uuid.UUID(item["id"]))
            occurred = datetime.fromisoformat(item["occurred_at"].replace("Z", "+00:00"))
            event_type = str(item["event_type"])[:80]
            details = item.get("details") or {}
            if await db.get(ActivityEvent, event_id):
                continue
            db.add(ActivityEvent(
                id=event_id, device_id=device.id, event_type=event_type,
                occurred_at=occurred, details=details if isinstance(details, dict) else {},
            ))
            inserted += 1
        except (KeyError, ValueError, TypeError):
            continue
    await db.commit()
    return {"accepted": inserted, "received": len(items)}
