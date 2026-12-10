import pytest
from sqlalchemy import select
from app.models import OwnerAccount, WebSession
from app.security import hash_password, digest


@pytest.mark.asyncio
async def test_dashboard_requires_authentication(api_client):
    client, _ = api_client
    response = await client.get("/")
    assert response.status_code == 401
    login_page = await client.get("/login")
    assert login_page.status_code == 200


@pytest.mark.asyncio
async def test_owner_login_and_csrf_logout(api_client):
    client, session_factory = api_client
    async with session_factory() as db:
        db.add(OwnerAccount(email="owner@example.com", password_hash=hash_password("a-very-long-test-password")))
        await db.commit()

    response = await client.post(
        "/login",
        data={"email": "owner@example.com", "password": "a-very-long-test-password"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "activity_session" in response.cookies

    dashboard = await client.get("/")
    assert dashboard.status_code == 200
    assert "Overview" in dashboard.text

    raw_token = response.cookies["activity_session"]
    async with session_factory() as db:
        session = await db.scalar(select(WebSession).where(WebSession.token_hash == digest(raw_token)))
        csrf = session.csrf_token

    logout = await client.post("/logout", data={"csrf_token": csrf}, follow_redirects=False)
    assert logout.status_code == 303
    denied = await client.get("/")
    assert denied.status_code == 401


@pytest.mark.asyncio
async def test_public_registration_is_not_available(api_client):
    client, _ = api_client
    response = await client.post("/register", data={"email": "another@example.com"})
    assert response.status_code == 404
