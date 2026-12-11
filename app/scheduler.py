from datetime import date

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import HTTPException

from .config import settings
from .database import SessionLocal
from .services import generate_snapshot, prev_month_start

# Initialize the scheduler
scheduler = BackgroundScheduler()


def _month_end_job() -> None:
    """
    Job that runs automatically to generate the snapshot for the previous month.
    """
    db = SessionLocal()
    try:
        for_month = prev_month_start(date.today())
        try:
            snap = generate_snapshot(db, generated_by=None, for_month=for_month)
            print(f"[scheduler] Snapshot created for {snap.snapshot_month:%Y-%m}")
        except HTTPException as exc:
            # If the snapshot already exists, we catch the HTTPException here
            # so the background scheduler doesn't crash.
            print(f"[scheduler] Skipped snapshot: {exc.detail}")
    except Exception as exc:  # noqa: BLE001
        print(f"[scheduler] Snapshot job failed: {exc}")
    finally:
        db.close()


def start_scheduler() -> None:
    """
    Starts the background scheduler and registers the month-end job.
    """
    scheduler.add_job(
        _month_end_job,
        CronTrigger(day=settings.snapshot_day, hour=0, minute=5),
        id="monthly_snapshot",
        replace_existing=True,
    )
    scheduler.start()
    print(f"[scheduler] Started. Will run snapshot on day {settings.snapshot_day} of each month.")


def shutdown_scheduler() -> None:
    """
    Gracefully shuts down the scheduler when the FastAPI app stops.
    """
    if scheduler.running:
        scheduler.shutdown(wait=False)
        print("[scheduler] Shut down.")