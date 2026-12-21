"""Human-readable sync report compatibility in the existing task text column."""
from __future__ import annotations

NOTICE_MARKER = '\n同步提示：\n'


def join_sync_messages(error: str | None, notices: dict[str, str]) -> str | None:
    notice = '\n'.join(f'{key}: {message}' for key, message in notices.items())[:6000]
    if not notice:
        return error
    return (error or '')[:4000] + NOTICE_MARKER + notice


def split_sync_messages(message: str | None) -> tuple[str | None, str | None]:
    error, marker, notice = (message or '').partition(NOTICE_MARKER)
    return error or None, (notice or None) if marker else None
