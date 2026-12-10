from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.db import engine
from app.models import Base
from app.routes import auth, dashboard, devices, screenshots, commands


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
    async with SessionLocal() as db:
        await db.execute(text("SELECT 1"))
    return {"status": "ready"}
