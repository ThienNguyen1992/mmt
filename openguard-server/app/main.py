from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import app.models  # noqa: F401 (ensure models registered on Base.metadata)
from app.core.rate_limit import limiter
from app.database import Base, engine
from app.routers import auth, commands, dashboard, enroll, events, policy, reports, requests


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="OpenGuard Kids API", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

STATIC_DIR = Path(__file__).resolve().parents[1] / "dashboard" / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(auth.router)
app.include_router(enroll.router)
app.include_router(events.router)
app.include_router(policy.router)
app.include_router(commands.router)
app.include_router(dashboard.router)
app.include_router(reports.router)
app.include_router(requests.router)


@app.get("/health")
def health():
    return {"status": "ok"}
