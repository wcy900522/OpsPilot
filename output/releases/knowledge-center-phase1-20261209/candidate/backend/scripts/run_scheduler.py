"""Run the APScheduler process separately from the HTTP API workers."""
from __future__ import annotations

import logging
import signal
from threading import Event

from app.core.config import settings
from app.middleware.request_id import JsonLogFormatter, RequestIdLogFilter
from app.tasks.scheduler import shutdown_scheduler, start_scheduler

logger = logging.getLogger("opspilot.scheduler")


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for handler in logging.getLogger().handlers:
        handler.addFilter(RequestIdLogFilter())
        handler.setFormatter(JsonLogFormatter())


def run(stop_event: Event | None = None) -> None:
    """Start the singleton scheduler and stop it cleanly on SIGTERM/SIGINT."""
    _configure_logging()
    settings.validate_runtime_security()
    if not settings.scheduler_enabled:
        raise RuntimeError("scheduler worker requires SCHEDULER_ENABLED=true")

    stop_event = stop_event or Event()

    def request_stop(_signum, _frame) -> None:
        logger.info("scheduler stop requested")
        stop_event.set()

    previous_handlers: dict[int, object] = {}
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            previous_handlers[sig] = signal.signal(sig, request_stop)
        except ValueError:
            # Unit tests can call this from a non-main thread.
            pass

    try:
        start_scheduler()
        logger.info("scheduler worker started")
        stop_event.wait()
    finally:
        shutdown_scheduler()
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)
        logger.info("scheduler worker stopped")


if __name__ == "__main__":
    run()
