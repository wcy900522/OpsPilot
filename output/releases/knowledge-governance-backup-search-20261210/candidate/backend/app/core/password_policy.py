"""Password strength policy, shared by every set-password boundary.

Enforced in one place so the self-service change-password endpoint, the admin
password-reset endpoint and user creation cannot drift apart. The rules are
defined by the Phase 0 specification: 12-72 UTF-8 bytes, three character classes
and a weak-password denylist. The upper bound avoids bcrypt truncation.
"""
from __future__ import annotations

import secrets

MIN_LENGTH = 12
MAX_BYTES = 72

_COMMON_PASSWORDS = frozenset(
    {
        "password", "passw0rd", "password1", "password123", "admin", "admin123",
        "administrator", "12345678", "123456789", "1234567890", "qwertyuiop",
        "iloveyou", "letmein", "welcome", "welcome1", "changeme", "abc123456",
        "opspilot", "cloudcmdb", "root1234", "admin@123", "admin@123456",
    }
)

_LOWER = "abcdefghijkmnopqrstuvwxyz"
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_DIGITS = "23456789"
_SYMBOLS = "!#$%&()*+,-./:;<=>?@[]^_{|}~"


def validate_password_strength(password: str) -> None:
    """Raise :class:`ValueError` when ``password`` fails the policy."""
    if not password:
        raise ValueError("密码不能为空")

    encoded = password.encode("utf-8")
    if len(encoded) < MIN_LENGTH:
        raise ValueError(f"密码长度至少 {MIN_LENGTH} 字节")
    if len(encoded) > MAX_BYTES:
        # bcrypt silently ignores anything past 72 bytes, so a longer password
        # would give a false sense of strength.
        raise ValueError(f"密码过长：最多 {MAX_BYTES} 字节（当前 {len(encoded)} 字节）")

    classes = sum(
        (
            any(char.islower() for char in password),
            any(char.isupper() for char in password),
            any(char.isdigit() for char in password),
            any(not char.isalnum() for char in password),
        )
    )
    if classes < 3:
        raise ValueError("密码需包含小写字母、大写字母、数字、符号中的至少三类")

    if password.lower() in _COMMON_PASSWORDS:
        raise ValueError("密码过于常见，请更换")


def generate_temporary_password(length: int = 24) -> str:
    """Generate a one-time password that satisfies the shared strength policy."""
    if length < MIN_LENGTH or length > MAX_BYTES:
        raise ValueError(f"临时密码长度必须为 {MIN_LENGTH}-{MAX_BYTES} 字节")
    groups = (_LOWER, _UPPER, _DIGITS, _SYMBOLS)
    chars = [secrets.choice(group) for group in groups]
    alphabet = "".join(groups)
    chars.extend(secrets.choice(alphabet) for _ in range(length - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    password = "".join(chars)
    validate_password_strength(password)
    return password
