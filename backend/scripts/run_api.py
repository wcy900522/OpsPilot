"""Start the HTTP API with a bounded number of Uvicorn worker processes."""
from __future__ import annotations

import os
import sys

from app.core.config import settings


def command(web_concurrency: int, *, bind_host: str = "0.0.0.0") -> list[str]:
    return [
        "uvicorn",
        "app.main:app",
        "--host",
        bind_host,
        "--port",
        "8000",
        "--workers",
        str(web_concurrency),
    ]


def main() -> None:
    settings.validate_runtime_security()
    os.execvp(
        "uvicorn",
        command(settings.web_concurrency, bind_host=settings.api_bind_host),
    )


if __name__ == "__main__":
    main()
