import logging
import time
from datetime import datetime

from app.config import settings
from app.db import ensure_schema_current
from app.worker import run_collection_job, run_publication_cycle, run_instagram_promo_cycle
from app.core.logging import configure_logging

if __name__ == "__main__":
    configure_logging()
    logger = logging.getLogger(__name__)
    ensure_schema_current()
    logger.info("PromoBot worker started", extra={"event": "worker_started"})
    next_collection = 0.0
    while True:
        now = datetime.now()
        if time.monotonic() >= next_collection and settings.active_start_hour <= now.hour < settings.active_end_hour:
            logger.info("Collection cycle finished", extra={"event": "collection_cycle_finished", "context": run_collection_job()})
            next_collection = time.monotonic() + max(1, settings.poll_interval_min) * 60
        result = run_publication_cycle()
        if result["published"] or result["failed"]:
            logger.info("Publication queue cycle finished", extra={"event": "publication_cycle_finished", "context": result})
        promo_result = run_instagram_promo_cycle()
        if promo_result["published"] or promo_result["failed"]:
            logger.info("Instagram promo cycle finished", extra={"event": "instagram_promo_cycle_finished", "context": promo_result})
        time.sleep(15)
