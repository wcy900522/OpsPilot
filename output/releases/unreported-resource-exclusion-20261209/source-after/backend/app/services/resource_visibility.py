"""Shared display scope for operational inventory, independent of collection.

Apply before counting/pagination. Keep raw inventory available to synchronization,
DNS relationships and billing; newly discovered records obey this same rule.
Unknown is a reported but unrecognized state and remains available for diagnosis.
"""
from sqlalchemy import func

from app.models.cloud_resource import CloudResource
from app.models.enums import ResourceStatus


def resource_display_condition():
    """Hide absent and explicitly unreported status from management views."""
    status = func.lower(func.trim(func.coalesce(CloudResource.status, "")))
    return status.not_in(("", ResourceStatus.UNREPORTED.value.lower()))
