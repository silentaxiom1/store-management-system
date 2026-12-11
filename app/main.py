from contextlib import asynccontextmanager

from fastapi import FastAPI

from .database import Base, engine
from . import models  # noqa: F401  (ensures tables are registered)
from .routers import admin, auth, items, notifications, reports, requests, snapshots
from .scheduler import shutdown_scheduler, start_scheduler

from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse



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
app.include_router(admin.router)
app.include_router(admin.router)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def read_root():
    return RedirectResponse(url="/static/login.html")


@app.get("/employee")
def read_employee_dashboard():
    return RedirectResponse(url="/static/employee.html")
    

@app.get("/manager")
def read_manager_dashboard():
    return RedirectResponse(url="/static/manager.html")
 
 
@app.get("/branch")
def read_branch_dashboard():
    return RedirectResponse(url="/static/branch.html")    
    

@app.get("/admin-dashboard")
def read_admin_dashboard():
    return RedirectResponse(url="/static/admin.html")

@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


