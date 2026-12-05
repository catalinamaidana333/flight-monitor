import logging
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import SearchConfig
from app.providers.ignav import IgnavClient
from app.services.monitor import MonitoringAlreadyRunningError, run_full_monitoring
from app.services.seed import ensure_initial_data

logger = logging.getLogger(__name__)

MONITOR_JOB_ID = "daily_flight_monitor"
_scheduler: AsyncIOScheduler | None = None


async def _scheduled_monitor_task() -> None:
    db = SessionLocal()
    try:
        client = IgnavClient()
        await run_full_monitoring(db, client, trigger_type="SCHEDULED")
    except MonitoringAlreadyRunningError:
        logger.warning("Ejecución programada omitida: ya hay un monitoreo en curso.")
    except Exception:
        logger.exception("Error inesperado en la ejecución programada del monitoreo.")
    finally:
        db.close()


def _load_schedule_settings() -> tuple[bool, int, int, str]:
    db = SessionLocal()
    try:
        ensure_initial_data(db)
        cfg = db.scalar(select(SearchConfig).limit(1))
        assert cfg is not None
        return cfg.scheduler_enabled, cfg.schedule_hour, cfg.schedule_minute, cfg.timezone
    finally:
        db.close()


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return

    enabled, hour, minute, tz_name = _load_schedule_settings()
    _scheduler = AsyncIOScheduler(timezone=ZoneInfo(tz_name))
    _scheduler.start()
    if enabled:
        _scheduler.add_job(
            _scheduled_monitor_task,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=ZoneInfo(tz_name)),
            id=MONITOR_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )


def reschedule_monitor_job(enabled: bool, hour: int, minute: int, tz_name: str) -> None:
    if _scheduler is None or not _scheduler.running:
        return
    if _scheduler.get_job(MONITOR_JOB_ID) is not None:
        _scheduler.remove_job(MONITOR_JOB_ID)
    if enabled:
        _scheduler.add_job(
            _scheduled_monitor_task,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=ZoneInfo(tz_name)),
            id=MONITOR_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def get_scheduler_status() -> dict[str, Any]:
    if _scheduler is None or not _scheduler.running:
        return {"running": False, "job_scheduled": False, "next_run_time": None}
    job = _scheduler.get_job(MONITOR_JOB_ID)
    return {
        "running": True,
        "job_scheduled": job is not None,
        "next_run_time": job.next_run_time.isoformat() if job and job.next_run_time else None,
    }
