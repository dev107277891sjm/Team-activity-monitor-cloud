import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete
from app.db import SessionLocal
from app.models import (
    Screenshot, ActivityEvent, AuditEvent, DeviceCommand,
    WebSession, DeviceEnrollmentToken,
)
from app.config import settings


async def run():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.retention_days)
    async with SessionLocal() as db:
        result = await db.execute(delete(Screenshot).where(Screenshot.captured_at < cutoff))
        deleted_screenshots = result.rowcount or 0
        await db.execute(delete(ActivityEvent).where(ActivityEvent.occurred_at < cutoff))
        await db.execute(delete(AuditEvent).where(AuditEvent.occurred_at < cutoff))
        await db.execute(delete(DeviceCommand).where(DeviceCommand.created_at < cutoff))
        await db.execute(delete(WebSession).where(WebSession.expires_at < now))
        await db.execute(delete(DeviceEnrollmentToken).where(DeviceEnrollmentToken.expires_at < now))
        await db.commit()
    print(
        f"Retention cleanup completed; deleted {deleted_screenshots} screenshot records "
        f"older than {settings.retention_days} days."
    )


if __name__ == "__main__":
    asyncio.run(run())
