from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from app.db import engine
from app.routes import auth, dashboard, devices, screenshots, commands
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title="Team Activity Monitor", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(devices.router, prefix="/api/v1")
app.include_router(screenshots.router, prefix="/api/v1")
app.include_router(commands.router, prefix="/api/v1")


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz():
    from sqlalchemy import text
    from app.db import SessionLocal
    if not settings.storage_configured:
        raise HTTPException(status_code=503, detail="S3-compatible object storage is not configured")
    async with SessionLocal() as db:
        await db.execute(text("SELECT 1"))
    return {"status": "ready"}
