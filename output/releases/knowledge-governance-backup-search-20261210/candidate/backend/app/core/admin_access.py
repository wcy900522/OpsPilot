"""Optional network and second-factor policy for privileged web sessions."""
from __future__ import annotations

import base64
from functools import lru_cache
import hmac
from ipaddress import ip_address, ip_network
import json
import os
import re
import stat
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.core.config import settings
from app.core.exceptions import AuthError
from app.models.enums import UserRole

_STEP = 30


@lru_cache(maxsize=8)
def _networks(config: str):
    return tuple(ip_network(value.strip(), strict=False) for value in config.split(",") if value.strip())


@lru_cache(maxsize=4)
def _factors(path: str) -> dict[str, bytes]:
    try:
        if not os.path.isabs(path):
            raise ValueError
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as file:
            metadata = os.fstat(file.fileno())
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid not in {0, os.geteuid()}
                    or stat.S_IMODE(metadata.st_mode) & 0o7137 or metadata.st_size > 65536):
                raise ValueError
            factors = json.load(file)
        if not isinstance(factors, dict) or not factors:
            raise ValueError
        keys = {}
        for user_id, value in factors.items():
            if not re.fullmatch(r"[1-9][0-9]*", user_id) or not isinstance(value, str):
                raise ValueError
            encoded = value.strip().upper()
            padding = "=" * (-len(encoded) % 8)
            key = base64.b32decode(encoded + padding)
            if len(key) < 20:
                raise ValueError
            keys[user_id] = key
        return keys
    except (OSError, ValueError, TypeError):
        raise RuntimeError("ADMIN_MFA_SECRETS_FILE must be a restricted JSON file of administrator IDs and Base32 keys") from None


def validate_configuration(cidrs: str, factor_file: str) -> None:
    if cidrs and not _networks(cidrs):
        raise RuntimeError("ADMIN_ACCESS_CIDRS must contain a network")
    if factor_file:
        _factors(factor_file)


def require_admin_network(role: str, client_address: str | None) -> None:
    if role != UserRole.ADMIN.value or not settings.admin_access_cidrs:
        return
    if client_address and any(ip_address(client_address) in network for network in _networks(settings.admin_access_cidrs)):
        return
    raise AuthError("请通过授权的管理网络登录")


def _factor_tag(user_id: int, secret: bytes) -> str:
    identity = f"admin-totp:{user_id}:".encode()
    return hmac.digest(settings.jwt_secret_key.encode(), identity + secret, "sha256").hex()


def require_admin_session(user_id: int, role: str, payload: dict, client_address: str | None) -> None:
    require_admin_network(role, client_address)
    if role == UserRole.ADMIN.value and settings.admin_mfa_secrets_file:
        key = _factors(settings.admin_mfa_secrets_file).get(str(user_id))
        tag = payload.get("admin_mfa")
        if key is None or not isinstance(tag, str) or not hmac.compare_digest(tag.encode(), _factor_tag(user_id, key).encode()):
            raise AuthError("请重新登录并完成管理员验证")


def match_admin_factor(user_id: int, code: str) -> tuple[int, str] | None:
    key = _factors(settings.admin_mfa_secrets_file).get(str(user_id))
    if key is None or not re.fullmatch(r"[0-9]{6}", code):
        return None
    authenticator = TOTP(key, 6, hashes.SHA1(), _STEP)
    current = int(time.time()) // _STEP
    for interval in (current, current - 1, current + 1):
        try:
            authenticator.verify(code.encode("ascii"), interval * _STEP)
            return interval, _factor_tag(user_id, key)
        except InvalidToken:
            continue
    return None
