import secrets
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import (
    OwnerAccount, Device, Screenshot, ActivityEvent, DeviceCommand,
    DeviceEnrollmentToken, AuditEvent,
)
from app.security import current_owner, digest
from app.storage import get_storage
from app.templates import templates

router = APIRouter()


def check_csrf(request: Request, submitted: str) -> None:
    expected = getattr(request.state, "csrf_token", None)
    if not expected or not secrets.compare_digest(expected, submitted):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


@router.get("/", response_class=HTMLResponse)
async def overview(
    request: Request, owner: OwnerAccount = Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    devices = (await db.scalars(select(Device).order_by(desc(Device.last_seen_at)))).all()
    screenshot_count = await db.scalar(select(func.count()).select_from(Screenshot).where(Screenshot.status == "available"))
    pending_count = await db.scalar(select(func.count()).select_from(Screenshot).where(Screenshot.status == "pending"))
    events = (await db.scalars(select(ActivityEvent).order_by(desc(ActivityEvent.occurred_at)).limit(12))).all()
    return templates.TemplateResponse(request, "dashboard.html", {
        "owner": owner, "devices": devices, "screenshot_count": screenshot_count or 0,
        "pending_count": pending_count or 0, "events": events,
        "csrf_token": request.state.csrf_token,
    })


@router.get("/timeline", response_class=HTMLResponse)
async def timeline(
    request: Request, owner: OwnerAccount = Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    events = (await db.scalars(select(ActivityEvent).order_by(desc(ActivityEvent.occurred_at)).limit(300))).all()
    shots = (await db.scalars(select(Screenshot).where(Screenshot.status == "available").order_by(desc(Screenshot.captured_at)).limit(300))).all()
    items = [{"kind": "event", "at": e.occurred_at, "title": e.event_type.replace("_", " ").title(),
              "details": e.details, "id": e.id} for e in events]
    items += [{"kind": "screenshot", "at": s.captured_at, "title": "Screenshot captured",
               "details": {"screenshot_id": s.id, "width": s.width, "height": s.height}, "id": s.id} for s in shots]
    items.sort(key=lambda x: x["at"], reverse=True)
    return templates.TemplateResponse(request, "timeline.html", {
        "owner": owner, "items": items[:400], "csrf_token": request.state.csrf_token,
    })


@router.get("/gallery", response_class=HTMLResponse)
async def gallery(
    request: Request, owner: OwnerAccount = Depends(current_owner),
    db: AsyncSession = Depends(get_db), page: int = 1,
):
    page = max(1, page)
    rows = (await db.scalars(
        select(Screenshot).where(Screenshot.status == "available")
        .order_by(desc(Screenshot.captured_at)).offset((page - 1) * 60).limit(60)
    )).all()
    storage = get_storage()
    cards = [{
        "id": row.id, "captured_at": row.captured_at, "width": row.width, "height": row.height,
        "thumbnail_url": storage.presign_get(row.thumbnail_key),
        "original_url": storage.presign_get(row.original_key),
    } for row in rows]
    return templates.TemplateResponse(request, "gallery.html", {
        "owner": owner, "screenshots": cards, "page": page,
        "csrf_token": request.state.csrf_token,
    })


@router.get("/devices", response_class=HTMLResponse)
async def device_page(
    request: Request, owner: OwnerAccount = Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    devices = (await db.scalars(select(Device).order_by(Device.name))).all()
    return templates.TemplateResponse(request, "devices.html", {
        "owner": owner, "devices": devices, "pairing_token": None,
        "csrf_token": request.state.csrf_token,
    })


@router.post("/devices/enrollment-token", response_class=HTMLResponse)
async def create_enrollment_token(
    request: Request, csrf_token: str = Form(...),
    owner: OwnerAccount = Depends(current_owner), db: AsyncSession = Depends(get_db),
):
    check_csrf(request, csrf_token)
    raw = secrets.token_urlsafe(32)
    db.add(DeviceEnrollmentToken(
        token_hash=digest(raw), expires_at=datetime.now(timezone.utc) + timedelta(minutes=10)
    ))
    db.add(AuditEvent(id=str(uuid.uuid4()), action="device_enrollment_token_created"))
    await db.commit()
    devices = (await db.scalars(select(Device).order_by(Device.name))).all()
    return templates.TemplateResponse(request, "devices.html", {
        "owner": owner, "devices": devices, "pairing_token": raw,
        "csrf_token": request.state.csrf_token,
    })


@router.post("/devices/{device_id}/commands")
async def send_command(
    device_id: str, request: Request, command_type: str = Form(...),
    csrf_token: str = Form(...), owner: OwnerAccount = Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    check_csrf(request, csrf_token)
    allowed = {"pause_capture", "resume_capture", "restart_agent", "stop_capture",
               "enable_client", "disable_client", "update_client"}
    if command_type not in allowed:
        raise HTTPException(status_code=400, detail="Unsupported command")
    device = await db.get(Device, device_id)
    if not device or device.is_revoked:
        raise HTTPException(status_code=404, detail="Device not found")
    if command_type in {"resume_capture", "enable_client"}:
        device.capture_enabled = True
    if command_type in {"pause_capture", "stop_capture", "disable_client"}:
        device.capture_enabled = False
    command = DeviceCommand(
        id=str(uuid.uuid4()), device_id=device_id, command_type=command_type,
        payload={}, expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db.add(command)
    db.add(AuditEvent(id=str(uuid.uuid4()), action=f"command:{command_type}", target_id=device_id))
    await db.commit()
    return RedirectResponse("/devices", status_code=303)


@router.post("/devices/{device_id}/revoke")
async def revoke_device(
    device_id: str, request: Request, csrf_token: str = Form(...),
    owner: OwnerAccount = Depends(current_owner), db: AsyncSession = Depends(get_db),
):
    check_csrf(request, csrf_token)
    device = await db.get(Device, device_id)
    if device:
        device.is_revoked = True
        db.add(AuditEvent(id=str(uuid.uuid4()), action="device_revoked", target_id=device_id))
        await db.commit()
    return RedirectResponse("/devices", status_code=303)
