"""Versioned at-rest encryption for reusable cloud account credentials."""
from __future__ import annotations

import base64
import binascii
import os
import stat
from functools import lru_cache
from typing import Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings
from app.core.crypto import decrypt, encrypt, mask_plaintext

LEGACY_PREFIX = "enc:v1:"
BOUND_PREFIX = "enc:v2:"
FIELDS = ("access_key", "secret_key")
CredentialField = Literal["access_key", "secret_key"]
_NONCE_BYTES = 12
_KEY_BYTES = 32


class CloudCredentialError(RuntimeError):
    """Safe diagnostic for a cloud credential or its local key file."""


@lru_cache(maxsize=2)
def load_cloud_credential_key(path: str) -> bytes:
    if not os.path.isabs(path):
        raise CloudCredentialError("CLOUD_ACCOUNT_KEY_FILE must be an absolute path")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as key_file:
            metadata = os.fstat(key_file.fileno())
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid not in {0, os.geteuid()}
                or stat.S_IMODE(metadata.st_mode) & 0o7137
            ):
                raise CloudCredentialError("CLOUD_ACCOUNT_KEY_FILE has unsafe ownership or permissions")
            key = key_file.read(_KEY_BYTES + 1)
    except OSError:
        raise CloudCredentialError("Cannot open CLOUD_ACCOUNT_KEY_FILE securely") from None
    if len(key) != _KEY_BYTES or key == bytes(_KEY_BYTES):
        raise CloudCredentialError("CLOUD_ACCOUNT_KEY_FILE must contain a generated 32-byte binary key")
    return key


def _context(account_id: int, cloud_type: str, field: CredentialField) -> bytes:
    if not account_id or field not in FIELDS:
        raise CloudCredentialError("Cloud credential account or field is invalid")
    return f"opspilot:cloud-account:v2:{account_id}:{cloud_type}:{field}".encode("utf-8")


def seal_cloud_credential(
    plaintext: str, account_id: int, cloud_type: str, field: CredentialField, *, bound: bool | None = None,
) -> str:
    if not plaintext or plaintext.startswith("enc:"):
        raise CloudCredentialError("Cloud credential must contain a provider-issued value")
    use_binding = settings.cloud_account_bound_writes if bound is None else bound
    if not use_binding:
        return encrypt(plaintext)
    cipher = AESGCM(load_cloud_credential_key(settings.cloud_account_key_file))
    nonce = os.urandom(_NONCE_BYTES)
    encrypted = cipher.encrypt(nonce, plaintext.encode("utf-8"), _context(account_id, cloud_type, field))
    return BOUND_PREFIX + base64.b64encode(nonce + encrypted).decode("ascii")


def read_cloud_credential(value: str, account_id: int, cloud_type: str, field: CredentialField) -> str:
    try:
        if value.startswith(BOUND_PREFIX):
            cipher = AESGCM(load_cloud_credential_key(settings.cloud_account_key_file))
            packed = base64.b64decode(value[len(BOUND_PREFIX):], validate=True)
            nonce, encrypted = packed[:_NONCE_BYTES], packed[_NONCE_BYTES:]
            return cipher.decrypt(nonce, encrypted, _context(account_id, cloud_type, field)).decode("utf-8")
        if value.startswith(LEGACY_PREFIX) or not value.startswith("enc:"):
            return decrypt(value) or ""
    except (InvalidTag, ValueError, binascii.Error):
        pass
    raise CloudCredentialError("Cloud credential failed integrity verification") from None


def masked_cloud_access_key(value: str, account_id: int, cloud_type: str) -> str:
    try:
        plaintext = read_cloud_credential(value, account_id, cloud_type, "access_key")
    except CloudCredentialError:
        return "********"
    return mask_plaintext(plaintext)
