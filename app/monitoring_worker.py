"""Standalone collector for historical metrics across configured clusters.

Run one collector process per Elastic Lens installation:
    python -m app.monitoring_worker
"""

import logging
import os
import time

from app.connections import list_connections
from app.elasticsearch import reset_current_connection, set_current_connection
from app.main import cluster_overview
from app.monitoring import record_snapshot

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)


def run() -> None:
    interval = max(15, int(os.getenv("ELASTIC_LENS_MONITOR_INTERVAL_SECONDS", "60")))
    retention = max(1, int(os.getenv("ELASTIC_LENS_MONITOR_RETENTION_DAYS", "30")))
    logger.info("Starting Elastic Lens metrics collector (interval=%ss)", interval)
    while True:
        profiles = [None, *(item["id"] for item in list_connections())]
        for connection_id in profiles:
            token = set_current_connection(connection_id)
            try:
                snapshot = cluster_overview()
                record_snapshot(
                    snapshot,
                    retention_days=retention,
                    connection_id=connection_id,
                )
                logger.debug(
                    "Recorded metrics for %s",
                    snapshot.get("cluster_name") or "default connection",
                )
            except Exception:
                logger.exception(
                    "Monitoring collection failed for connection %s; will retry",
                    connection_id or "default",
                )
            finally:
                reset_current_connection(token)
        time.sleep(interval)


if __name__ == "__main__":
    run()
