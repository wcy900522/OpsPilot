"""Stable, bounded storage keys for vendor types outside the common catalogue."""
from __future__ import annotations
import hashlib

class NativeResourceType(str):
    @property
    def value(self):
        return str(self)


def native_type_code(cloud: str, native: str) -> NativeResourceType:
    code = (cloud + '::' + native).upper()
    if len(code) > 32:
        code = cloud.upper() + '::' + hashlib.sha256(native.encode()).hexdigest()[:20].upper()
    return NativeResourceType(code)
