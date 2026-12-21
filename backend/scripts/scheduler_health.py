"""Container health probe for the dedicated scheduler process."""
from __future__ import annotations

import sys
import time

from app.tasks.scheduler import HEARTBEAT_PATH


def healthy() -> bool:
    try:
        timestamp = float(HEARTBEAT_PATH.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return False
    age = time.time() - timestamp
    return 0 <= age < 45


if __name__ == "__main__":
    sys.exit(0 if healthy() else 1)
