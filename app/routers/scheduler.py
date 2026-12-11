from datetime import date

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import HTTPException

from .config import settings
from .database import SessionLocal
from .services import generate_snapshot, prev_month_start

scheduler = BackgroundScheduler()


def _month_end_job() -> None:
    db = SessionLocal()
    try:
        for_month = prev_month_start(date.today())
        try:
            snap = generate_snapshot(db, generated_by=None, for_month=for_month)
            print(f"[scheduler] Snapshot created for {snap.snapshot_month:%Y-%m}")
        except HTTPException as exc:
            print(f"[scheduler] Skipped snapshot: {exc.detail}")
    except Exception as exc:  # noqa: BLE001
        print(f"[scheduler] Snapshot job failed: {exc}")
    finally:
        db.close()


def start_scheduler() -> None:
    scheduler.add_job(
        _month_end_job,
        CronTrigger(day=settings.snapshot_day, hour=0, minute=5),
        id="monthly_snapshot",
        replace_existing=True,
    )
    scheduler.start()


def shutdown_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)