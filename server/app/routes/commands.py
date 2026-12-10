from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import Device, DeviceCommand, utcnow
from app.schemas import CommandAck
from app.security import current_device

router = APIRouter(prefix="/devices", tags=["commands"])


@router.get("/{device_id}/commands/next")
async def next_command(device_id: str, device: Device = Depends(current_device),
                       db: AsyncSession = Depends(get_db)):
    if device.id != device_id:
        raise HTTPException(status_code=403)
    now = datetime.now(timezone.utc)
    rows = (await db.scalars(select(DeviceCommand).where(
        DeviceCommand.device_id == device.id, DeviceCommand.status == "queued",
        DeviceCommand.expires_at > now
    ).order_by(DeviceCommand.created_at).limit(5))).all()
    if not rows:
        return {"commands": []}
    for row in rows:
        row.status = "delivered"
    await db.commit()
    return {"commands": [
        {"id": row.id, "type": row.command_type, "payload": row.payload, "expires_at": row.expires_at.isoformat()}
        for row in rows
    ]}


@router.post("/commands/{command_id}/acknowledge")
async def acknowledge(command_id: str, payload: CommandAck,
                      device: Device = Depends(current_device),
                      db: AsyncSession = Depends(get_db)):
    command = await db.get(DeviceCommand, command_id)
    if not command or command.device_id != device.id:
        raise HTTPException(status_code=404)
    if command.status in {"completed", "failed", "expired"}:
        return {"ok": True, "status": command.status}
    if payload.status not in {"completed", "failed"}:
        raise HTTPException(status_code=422, detail="Invalid acknowledgement status")
    command.status = payload.status
    command.acknowledged_at = utcnow()
    command.result = (payload.result or "")[:2000]
    await db.commit()
    return {"ok": True, "status": command.status}
