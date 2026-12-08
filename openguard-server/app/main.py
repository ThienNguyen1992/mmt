import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import app.models  # noqa: F401 (ensure models registered on Base.metadata)
from app.core.rate_limit import limiter
from app.database import Base, engine
from app.routers import (
    admin,
    audit,
    auth,
    commands,
    dashboard,
    enroll,
    events,
    policy,
    privacy,
    reports,
    requests,
)
from app.services.retention_service import run_retention_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    stop_event = asyncio.Event()
    retention_task = asyncio.create_task(run_retention_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        retention_task.cancel()
        try:
            await retention_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="OpenGuard Kids API", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(admin.router)
app.include_router(auth.router)
app.include_router(enroll.router)
app.include_router(events.router)
app.include_router(policy.router)
app.include_router(commands.router)
app.include_router(dashboard.router)
app.include_router(reports.router)
app.include_router(requests.router)
app.include_router(audit.router)
app.include_router(privacy.router)


@app.get("/health")
def health():
    return {"status": "ok"}
