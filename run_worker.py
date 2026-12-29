import time
from datetime import datetime
from app.config import settings
from app.db import init_db
from app.worker import run_collection_cycle

if __name__ == "__main__":
    init_db()
    print("PromoBot worker iniciado")
    while True:
        now = datetime.now()
        if settings.active_start_hour <= now.hour < settings.active_end_hour:
            print(run_collection_cycle())
        time.sleep(max(1, settings.poll_interval_min) * 60)
