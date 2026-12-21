"""Small conversion helpers shared by optional vendor SDK integrations."""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from enum import Enum
from collections.abc import Mapping
from typing import Any


def as_dict(value: Any) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return {str(key): json_value(val) for key, val in value.items()}
    if hasattr(value, "to_dict"):
        return json_value(value.to_dict())
    if hasattr(value, "to_map"):
        return json_value(value.to_map())
    if is_dataclass(value):
        return json_value(asdict(value))
    swagger_types = getattr(value, "swagger_types", {})
    if swagger_types:
        return {
            name: json_value(getattr(value, name, None))
            for name in swagger_types
        }
    return {
        key: json_value(val)
        for key, val in vars(value).items()
        if not key.startswith("_")
    }


def json_value(value: Any) -> Any:
    """Convert SDK models into values safe for PostgreSQL JSONB."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): json_value(val) for key, val in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_value(item) for item in value]
    if hasattr(value, "to_dict"):
        return json_value(value.to_dict())
    if is_dataclass(value):
        return json_value(asdict(value))
    swagger_types = getattr(value, "swagger_types", {})
    if swagger_types:
        return {
            name: json_value(getattr(value, name, None))
            for name in swagger_types
        }
    return str(value)


def value(data: dict, *keys: str, default=None):
    for key in keys:
        if key in data and data[key] is not None:
            return data[key]
    return default
