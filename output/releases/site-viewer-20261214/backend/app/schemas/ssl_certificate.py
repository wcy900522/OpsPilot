from datetime import datetime
import ipaddress
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CertificateStatus = Literal["disabled", "pending", "error", "not_yet_valid", "expired", "critical", "warning", "invalid", "healthy"]


class CertificateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain: str = Field(max_length=253)
    port: int = Field(443, ge=1, le=65535)
    name: str = Field("", max_length=128)
    owner: str = Field("", max_length=128)
    notes: str = Field("", max_length=1024)
    enabled: bool = True
    warning_days: int = Field(30, ge=1, le=365)
    critical_days: int = Field(7, ge=1, le=365)
    check_interval_hours: int = Field(6, ge=1, le=168)

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str) -> str:
        value = value.strip().rstrip(".").lower()
        try:
            value = value.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ValueError("域名格式无效") from exc
        try:
            ipaddress.ip_address(value)
        except ValueError:
            pass
        else:
            raise ValueError("请输入域名，不支持 IP 地址")
        labels = value.split(".")
        if len(value) > 253 or len(labels) < 2 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
        ):
            raise ValueError("请输入完整域名，例如 example.com，不含协议、路径或通配符")
        return value

    @model_validator(mode="after")
    def validate_thresholds(self):
        if self.critical_days > self.warning_days:
            raise ValueError("紧急阈值不能大于提醒阈值")
        return self


class CertificateOut(CertificateInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: CertificateStatus
    days_remaining: int | None
    subject: str | None
    issuer: str | None
    serial_number: str | None
    fingerprint: str | None
    san_domains: list[str]
    not_before: datetime | None
    not_after: datetime | None
    verified: bool | None
    verification_error: str | None
    last_error: str | None
    last_checked_at: datetime | None
    last_success_at: datetime | None
    next_check_at: datetime | None
    last_notified_at: datetime | None
    notification_error: str | None
    created_at: datetime
    updated_at: datetime
