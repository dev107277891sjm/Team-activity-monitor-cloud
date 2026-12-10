import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, delete
from app.db import SessionLocal
from app.models import (
    Screenshot, ActivityEvent, AuditEvent, DeviceCommand,
    WebSession, DeviceEnrollmentToken,
)
from app.storage import get_storage


async def run():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=90)
    storage = get_storage()
    deleted = 0
    async with SessionLocal() as db:
        rows = (await db.scalars(select(Screenshot).where(Screenshot.captured_at < cutoff))).all()
        for row in rows:
            storage.delete(row.original_key)
            storage.delete(row.thumbnail_key)
            await db.delete(row)
            deleted += 1
        await db.execute(delete(ActivityEvent).where(ActivityEvent.occurred_at < cutoff))
        await db.execute(delete(AuditEvent).where(AuditEvent.occurred_at < cutoff))
        await db.execute(delete(DeviceCommand).where(DeviceCommand.created_at < cutoff))
        await db.execute(delete(WebSession).where(WebSession.expires_at < now))
        await db.execute(delete(DeviceEnrollmentToken).where(DeviceEnrollmentToken.expires_at < now))
        await db.commit()
    print(f"Retention cleanup completed; deleted {deleted} screenshot records older than 90 days.")


if __name__ == "__main__":
    asyncio.run(run())
