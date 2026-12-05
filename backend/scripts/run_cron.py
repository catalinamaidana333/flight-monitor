"""Script de ejecución diaria para cron (GitHub Actions / Task Scheduler).

Uso:
    python backend/scripts/run_cron.py
"""

import asyncio
import logging
import sys

from app.core.database import SessionLocal
from app.providers.ignav import IgnavClient
from app.services.monitor import MonitoringAlreadyRunningError, run_full_monitoring

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_cron")


async def main() -> int:
    db = SessionLocal()
    try:
        client = IgnavClient()
        run = await run_full_monitoring(db, client, trigger_type="SCHEDULED")
        logger.info(
            "Monitoreo finalizado | run_id=%s | status=%s | summary=%s",
            run.id,
            run.status,
            run.summary,
        )
        if run.status == "FAILED":
            logger.error("Error en ejecución: %s", run.error_message)
            return 1
        return 0
    except MonitoringAlreadyRunningError as exc:
        logger.warning("Ejecución omitida: %s", exc)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
