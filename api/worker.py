"""Dedicated background-worker process for production deployments."""

from __future__ import annotations

import logging
import signal

from api.app import start_background_services, stop_background_services
from api.routers._shared import _shutdown_event


def _request_shutdown(_signum, _frame) -> None:
    _shutdown_event.set()


def main() -> None:
    """Run singleton consumers and scheduled jobs outside API replicas."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)
    start_background_services()
    logging.getLogger("geolux.worker").info("GeoLux background worker started")
    try:
        while not _shutdown_event.wait(5):
            pass
    finally:
        stop_background_services()
        logging.getLogger("geolux.worker").info("GeoLux background worker stopped")


if __name__ == "__main__":
    main()
