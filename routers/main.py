from contextlib import asynccontextmanager

from fastapi import FastAPI

from .database import Base, engine
from . import models  # noqa: F401  (ensures tables are registered)
from .routers import auth, items, notifications, reports, requests, snapshots
from .scheduler import shutdown_scheduler, start_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(
    title="Store Management System",
    description=(
        "Employee → Store Manager → Branch Manager item-request workflow "
        "with monthly inventory snapshots."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(items.router)
app.include_router(requests.router)
app.include_router(notifications.router)
app.include_router(snapshots.router)
app.include_router(reports.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}