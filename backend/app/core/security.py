"""Security primitives: password hashing (bcrypt) and JWT access tokens.

Kept dependency-light on purpose: ``bcrypt`` and ``PyJWT`` directly instead of
passlib, which avoids the well-known passlib/bcrypt 4.x compatibility warnings.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional
import uuid

import bcrypt
import jwt

from app.core.config import settings


# --------------------------------------------------------------------------- #
# Password hashing (bcrypt)
# --------------------------------------------------------------------------- #
def hash_password(password: str) -> str:
    """Return a bcrypt hash for ``password`` (utf-8, salted).

    bcrypt silently truncates input to 72 bytes, so a password longer than that
    would have its tail ignored. We reject such input at the *set-password*
    boundary (this function is only used when creating/changing a password, not
    when verifying), turning a silent security foot-gun into a clear error.
    ``verify_password`` is deliberately left untouched so existing hashes keep
    validating.
    """
    encoded = password.encode("utf-8")
    if len(encoded) > 72:
        raise ValueError(
            "密码过长：bcrypt 最多支持 72 字节（当前 "
            f"{len(encoded)} 字节），请使用更短的密码。"
        )
    salt = bcrypt.gensalt(rounds=12)
    digest = bcrypt.hashpw(encoded, salt)
    return digest.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- #
# JWT access tokens
# --------------------------------------------------------------------------- #
def create_access_token(
    subject: str | int,
    *,
    extra_claims: Optional[dict[str, Any]] = None,
    expires_minutes: Optional[int] = None,
) -> str:
    """Create a signed JWT access token.

    ``subject`` is stored in the ``sub`` claim (stringified). ``extra_claims``
    can carry non-sensitive data such as the username / role.

    Every token carries a unique ``jti`` so it can be revoked individually (see
    ``app.services.auth_security_service``), and an ``iat`` so a per-user epoch
    can invalidate every token issued before a security change.
    """
    expire_minutes = min(60, (
        expires_minutes
        if expires_minutes is not None
        else settings.jwt_access_token_expire_minutes
    ))
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
        "jti": uuid.uuid4().hex,
        "type": "access",
    }
    if extra_claims:
        if {"sub", "iat", "exp", "jti", "type"}.intersection(extra_claims):
            raise ValueError("Reserved token claims cannot be overridden")
        payload.update(extra_claims)
    return jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode/verify a JWT. Raises ``jwt.PyJWTError`` subclasses on failure.

    Also enforces that the token was minted as an access token (defence in
    depth). ``create_access_token`` has always embedded ``type: "access"``, and
    it is the only token issuer in the codebase, so this check does not
    invalidate any currently valid session.
    """
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "iat", "exp", "jti", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("token is not an access token")
    if (
        not isinstance(payload["jti"], str)
        or not payload["jti"]
        or type(payload["iat"]) is not int
        or type(payload["exp"]) is not int
        or payload["exp"] <= payload["iat"]
        or payload["exp"] - payload["iat"] > 3600
    ):
        raise jwt.InvalidTokenError("invalid access token claims or lifetime")
    return payload
