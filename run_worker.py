import logging
import time
from datetime import datetime

from app.config import settings
from app.db import ensure_schema_current
from app.worker import run_collection_cycle
from app.core.logging import configure_logging

if __name__ == "__main__":
    configure_logging()
    logger = logging.getLogger(__name__)
    ensure_schema_current()
    logger.info("PromoBot worker started", extra={"event": "worker_started"})
    while True:
        now = datetime.now()
        if settings.active_start_hour <= now.hour < settings.active_end_hour:
            logger.info("Collection cycle finished", extra={"event": "collection_cycle_finished", "context": run_collection_cycle()})
        time.sleep(max(1, settings.poll_interval_min) * 60)
