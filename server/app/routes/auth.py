import secrets
import uuid
from fastapi import APIRouter, Depends, Form, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import OwnerAccount, WebSession, AuditEvent
from app.security import (
    verify_password, digest, new_session_values, current_owner,
    check_login_allowed, record_login_failure, clear_login_failures,
)
from app.config import settings
from app.templates import templates

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@router.post("/login", response_class=HTMLResponse)
async def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    client_key = request.client.host if request.client else "unknown"
    check_login_allowed(client_key)
    owner = await db.scalar(select(OwnerAccount).where(OwnerAccount.email == email.lower().strip()))
    if not owner or not owner.is_active or not verify_password(password, owner.password_hash):
        record_login_failure(client_key)
        return templates.TemplateResponse(
            request, "login.html", {"error": "Invalid email or password."}, status_code=401
        )
    clear_login_failures(client_key)
    raw_token, csrf, expires = new_session_values()
    db.add(WebSession(token_hash=digest(raw_token), csrf_token=csrf, expires_at=expires))
    db.add(AuditEvent(id=str(uuid.uuid4()), action="owner_login", details={"email": owner.email}))
    await db.commit()
    response = RedirectResponse("/", status_code=303)
    # The app is loopback-only. Permit a non-Secure cookie only for local HTTP
    # access; Tailscale Serve HTTPS requests retain the Secure attribute.
    secure_cookie = settings.cookie_secure and request.url.scheme.lower() == "https"
    response.set_cookie(
        settings.cookie_name, raw_token, httponly=True, secure=secure_cookie,
        samesite="strict", max_age=settings.session_ttl_hours * 3600, path="/",
    )
    return response


@router.post("/logout")
async def logout(
    request: Request,
    csrf_token: str = Form(...),
    owner: OwnerAccount = Depends(current_owner),
    db: AsyncSession = Depends(get_db),
):
    expected = getattr(request.state, "csrf_token", "")
    if not expected or not secrets.compare_digest(expected, csrf_token):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    token = request.cookies.get(settings.cookie_name, "")
    row = await db.scalar(select(WebSession).where(WebSession.token_hash == digest(token)))
    if row:
        await db.delete(row)
        await db.commit()
    response = RedirectResponse("/login", status_code=303)
    secure_cookie = settings.cookie_secure and request.url.scheme.lower() == "https"
    response.delete_cookie(
        settings.cookie_name, path="/", secure=secure_cookie, httponly=True, samesite="strict"
    )
    return response
