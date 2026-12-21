"""Shared CMDB filters for resources that are manageable servers."""
from __future__ import annotations

from sqlalchemy import and_, func

from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.models.enums import ResourceStatus, ResourceType

SERVER_RESOURCE_TYPES = {
    ResourceType.ECS.value,
    ResourceType.ECS.value.lower(),
    "CVM",
    "cvm",
}

RUNNING_STATUSES = {
    ResourceStatus.RUNNING.value,
    ResourceStatus.RUNNING.value.lower(),
    "running",
}

STOPPED_STATUSES = {
    ResourceStatus.STOPPED.value,
    ResourceStatus.STOPPED.value.lower(),
    "stopped",
}


def server_resource_condition():
    """Return SQLAlchemy condition for CMDB resources that are servers."""
    return and_(
        CloudResource.resource_type.in_(SERVER_RESOURCE_TYPES),
        CloudResource.inventory_state == "active",
        resource_display_condition(),
    )


def normalize_server_status_filter(status: str | None) -> set[str] | None:
    """Map UI status filters onto stored CMDB status variants."""
    if not status:
        return None

    normalized = status.strip()
    lowered = normalized.lower()
    if lowered == "running":
        return RUNNING_STATUSES
    if lowered == "stopped":
        return STOPPED_STATUSES
    return {normalized, lowered, normalized.capitalize()}


def running_status_condition():
    """Return SQLAlchemy condition for resources considered online."""
    return func.lower(CloudResource.status).in_({s.lower() for s in RUNNING_STATUSES})
