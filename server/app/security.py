import hashlib
import secrets
from datetime import datetime, timezone
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends, HTTPException, Request, status
from app.config import settings
from app.db import get_db
from app.models import OwnerAccount, WebSession, Device

password_hasher = PasswordHash.recommended()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return password_hasher.verify(password, hashed)
    except Exception:
        return False


async def current_owner(
    request: Request, db: AsyncSession = Depends(get_db)
) -> OwnerAccount:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    row = await db.scalar(select(WebSession).where(WebSession.token_hash == digest(token)))
    now = datetime.now(timezone.utc)
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        await db.delete(row)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    owner = await db.scalar(select(OwnerAccount).where(OwnerAccount.is_active.is_(True)))
    if not owner:
        raise HTTPException(status_code=503, detail="Owner account is not configured")
    request.state.csrf_token = row.csrf_token
    return owner


async def current_device(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Device:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Device authorization required")
    token = auth.removeprefix("Bearer ").strip()
    device = await db.scalar(select(Device).where(Device.token_hash == digest(token)))
    if not device or device.is_revoked:
        raise HTTPException(status_code=401, detail="Invalid or revoked device")
    return device


def new_session_values():
    from datetime import timedelta
    token = secrets.token_urlsafe(48)
    csrf = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours)
    return token, csrf, expires
