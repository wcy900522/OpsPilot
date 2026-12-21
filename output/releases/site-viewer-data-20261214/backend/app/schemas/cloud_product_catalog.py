"""Validated import format for official public catalog snapshots."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

Provider = Literal["aliyun", "tencent", "huawei", "volcengine", "baidu", "jdcloud", "ucloud"]
Category = Literal[
    "compute", "container", "network", "storage", "database", "middleware", "security", "observability",
    "cdn_edge", "big_data", "ai", "developer_tools", "iot", "domain_web", "media", "enterprise_other",
]
AdapterStatus = Literal["dedicated", "cross_service_only", "not_integrated", "unverified"]
Code = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[a-z0-9][a-z0-9._-]*$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class CatalogRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CatalogSource(CatalogRecord):
    key: Code
    url: HttpUrl
    fetched_at: AwareDatetime
    sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    source_updated_at: datetime | None = None
    role: Literal["product_listing", "product_reference", "api_metadata"]


class ResourceTypeEntry(CatalogRecord):
    resource_type_code: Code
    name: Title
    native_type: str | None = None
    api_service: str | None = None
    api_version: str | None = None
    list_action: str | None = None
    describe_action: str | None = None
    api_url: HttpUrl | None = None
    regions: list[str] | None = None
    scope: Literal["global", "regional", "unknown"] = "unknown"
    pagination: str | None = None
    permissions: list[str] | None = None
    adapter_status: AdapterStatus = "unverified"
    cmdb_type: str | None = None
    legacy_scan_type: str | None = None
    normalization: dict[str, str] | None = None


class ProductEntry(CatalogRecord):
    product_code: Code
    name: Title
    category: Category
    source_category: Title
    source_keys: list[Code] = Field(min_length=1)
    official_code: str | None = None
    english_name: str | None = None
    description: str | None = None
    product_url: HttpUrl | None = None
    documentation_url: HttpUrl | None = None
    api_url: HttpUrl | None = None
    regions: list[str] | None = None
    aliases: list[str] = Field(default_factory=list)
    status: Literal["listed", "preview", "deprecated", "retired"] = "listed"
    resource_types: list[ResourceTypeEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_type_codes(self):
        codes = [item.resource_type_code for item in self.resource_types]
        if len(codes) != len(set(codes)):
            raise ValueError(f"duplicate resource type in {self.product_code}")
        return self


class CatalogDataset(CatalogRecord):
    provider: Provider
    version: Annotated[Code, StringConstraints(max_length=64)]
    fetched_at: AwareDatetime
    official_total: int | None = Field(default=None, ge=1)
    sources: list[CatalogSource] = Field(min_length=1)
    products: list[ProductEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def check_keys(self):
        known = {source.key for source in self.sources}
        if len(known) != len(self.sources):
            raise ValueError("duplicate source key")
        seen = set()
        for product in self.products:
            if product.product_code in seen:
                raise ValueError(f"duplicate product code: {product.product_code}")
            if not known.issuperset(product.source_keys):
                raise ValueError(f"unknown source for {product.product_code}")
            seen.add(product.product_code)
        return self
