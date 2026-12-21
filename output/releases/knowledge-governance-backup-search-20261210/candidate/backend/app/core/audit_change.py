"""Small, explicit before/after snapshots for operation-audit records.

Endpoints call :func:`record_audit_change` after a database mutation commits,
or after observing an external action outcome that a DB rollback cannot undo.
The operation-log middleware owns serialization, redaction and
size limits, so this helper deliberately has no persistence dependency.
"""
from __future__ import annotations

from typing import Any

from starlette.requests import Request


def record_audit_change(
    request: Request | None,
    *,
    entity: str,
    entity_id: int | str | None,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    """Attach an allowlisted committed change or observed action outcome."""
    if request is None:
        # Service-oriented tests and internal callers retain their pre-audit
        # function signatures. HTTP requests always supply the ASGI Request.
        return
    state = request.scope.setdefault("state", {})
    changes = state.setdefault("audit_changes", [])
    changes.append(
        {
            "entity": entity,
            "entity_id": entity_id,
            "before": before,
            "after": after,
        }
    )
