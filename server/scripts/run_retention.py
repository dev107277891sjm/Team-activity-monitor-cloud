import asyncio
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, delete
from app.db import SessionLocal
from app.models import Screenshot, ActivityEvent, AuditEvent
from app.storage import get_storage


async def run():
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    storage = get_storage()
    deleted = 0
    async with SessionLocal() as db:
        rows = (await db.scalars(select(Screenshot).where(Screenshot.captured_at < cutoff))).all()
        for row in rows:
            for key in (row.original_key, row.thumbnail_key):
                try:
                    storage.delete(key)
                except Exception:
                    # Keep the metadata row if object cleanup fails so a later run can retry.
                    raise
            await db.delete(row)
            deleted += 1
        await db.execute(delete(ActivityEvent).where(ActivityEvent.occurred_at < cutoff))
        await db.execute(delete(AuditEvent).where(AuditEvent.occurred_at < cutoff))
        await db.commit()
    print(f"Retention cleanup completed; deleted {deleted} screenshot records older than 90 days.")


if __name__ == "__main__":
    asyncio.run(run())
