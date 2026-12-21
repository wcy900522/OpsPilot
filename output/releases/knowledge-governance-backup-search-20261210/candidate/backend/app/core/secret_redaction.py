"""Redact credentials contained in cloud diagnostics and provider payloads."""
from __future__ import annotations

import re
from urllib.parse import quote, quote_plus


REDACTED = "[redacted]"
_SENSITIVE_NAMES = (
    r"authorization|cookie|set[_-]?cookie|password|passwd|secret|token|ak|sk|"
    r"password[_-]?hash|(?:password|private[_-]?key)[_-]?encrypted|"
    r"access[_-]?key(?:[_-]?(?:id|secret))?|secret[_-]?(?:id|(?:access[_-]?)?key)|"
    r"(?:client|webhook)[_-]?secret|private[_-]?key|signature|"
    r"(?:(?:access|refresh|session|security|api)[_-]?)token|api[_-]?key|"
    r"credentials?|kube[_-]?config|user[_-]?data|cloud[_-]?init"
)
_SENSITIVE_FIELD = re.compile(rf"(?:{_SENSITIVE_NAMES})\Z", re.IGNORECASE)
_SECRET_SUFFIXES = ("password", "passwd", "secretkey", "clientsecret", "privatekey", "accesstoken")
_HEADER = re.compile(
    r"(\b(?:[\w-]+-)?authorization\b[\"']?\s*[:=]\s*)"
    r"(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\r\n,}]+)", re.IGNORECASE,
)
_ATTRIBUTE = re.compile(
    rf"(\b(?:{_SENSITIVE_NAMES})\b[\"']?\s*[:=]\s*)"
    r"(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^&\s,;\"'}]+)", re.IGNORECASE,
)
_URL_CREDENTIALS = re.compile(r"(\b[a-z][\w+.-]*://)[^/\s@]+:[^/\s@]+@", re.IGNORECASE)
_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL)


def redact_secret_text(message: str, *secrets: str) -> str:
    """Protect known secrets and common credential formats before output."""
    message = _PRIVATE_KEY.sub(REDACTED, message)
    message = _URL_CREDENTIALS.sub(rf"\g<1>{REDACTED}@", message)
    message = _HEADER.sub(rf"\g<1>{REDACTED}", message)
    message = _ATTRIBUTE.sub(rf"\g<1>{REDACTED}", message)
    for secret in sorted({item for item in secrets if isinstance(item, str) and item}, key=len, reverse=True):
        for spelling in {secret, quote(secret, safe=""), quote_plus(secret, safe="")}:
            if len(spelling) < 4:
                message = re.sub(rf"(?<!\w){re.escape(spelling)}(?!\w)", REDACTED, message)
            else:
                message = message.replace(spelling, REDACTED)
    return message


def _is_secret_field(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "").replace("_", "")
    return bool(_SENSITIVE_FIELD.fullmatch(normalized)) or normalized.endswith(_SECRET_SUFFIXES)


def redact_secret_fields(value):
    """Remove credential fields from provider JSON while retaining inventory fields."""
    if isinstance(value, dict):
        tag_name = value.get("Key", value.get("key"))
        secret_tag = isinstance(tag_name, str) and _is_secret_field(tag_name)
        return {
            key: REDACTED if secret_tag and str(key).lower() == "value" else redact_secret_fields(item)
            for key, item in value.items() if not _is_secret_field(str(key))
        }
    if isinstance(value, list):
        return [redact_secret_fields(item) for item in value]
    if isinstance(value, str):
        return redact_secret_text(value)
    return value
