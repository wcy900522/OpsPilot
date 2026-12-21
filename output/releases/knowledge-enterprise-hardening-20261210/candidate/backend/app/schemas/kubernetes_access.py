"""Validation contracts for Kubernetes data-scope grants."""
from __future__ import annotations

from datetime import datetime
import re

from pydantic import BaseModel, Field, model_validator


class KubernetesAccessGrantCreate(BaseModel):
    cluster_id: int = Field(gt=0)
    namespace: str = Field(default="*", min_length=1, max_length=253)
    user_id: int | None = Field(default=None, gt=0)
    role_id: int | None = Field(default=None, gt=0)
    expires_at: datetime | None = None
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def exactly_one_subject(self):
        if (self.user_id is None) == (self.role_id is None):
            raise ValueError("user_id和role_id必须且只能提供一个")
        self.namespace = self.namespace.strip()
        if self.namespace != "*" and (
            len(self.namespace) > 63
            or not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]*[a-z0-9])?", self.namespace)
        ):
            raise ValueError("Namespace不合法")
        return self
