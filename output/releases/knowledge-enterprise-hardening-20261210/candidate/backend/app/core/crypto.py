"""Symmetric encryption for cloud credentials (AccessKey / Secret) at rest.

Uses AES-256-GCM (authenticated encryption) from the ``cryptography`` library.
The 32-byte key is derived from ``settings.aes_secret_key`` via SHA-256 so any
length secret in the environment is accepted while the cipher always gets a
proper 256-bit key.

Stored format (base64 of):  ``nonce(12) || ciphertext || tag(16)``
A short ``enc:v1:`` prefix marks encrypted values so we can detect/skip
double-encryption and migrate formats later.
"""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

_PREFIX = "enc:v1:"
_NONCE_BYTES = 12


def _key() -> bytes:
    return hashlib.sha256(settings.aes_secret_key.encode("utf-8")).digest()


def encrypt(plaintext: str | None) -> str | None:
    """Encrypt a plaintext string. ``None``/empty passes through unchanged."""
    if plaintext is None or plaintext == "":
        return plaintext
    if isinstance(plaintext, str) and plaintext.startswith(_PREFIX):
        # already encrypted, do not double-encrypt
        return plaintext
    aesgcm = AESGCM(_key())
    nonce = os.urandom(_NONCE_BYTES)
    ct = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    blob = base64.b64encode(nonce + ct).decode("ascii")
    return f"{_PREFIX}{blob}"


def decrypt(ciphertext: str | None) -> str | None:
    """Decrypt a value produced by :func:`encrypt`.

    Values without the encryption prefix are returned as-is (tolerates legacy
    or manually-seeded plaintext rows).
    """
    if ciphertext is None or ciphertext == "":
        return ciphertext
    if not ciphertext.startswith(_PREFIX):
        return ciphertext
    raw = base64.b64decode(ciphertext[len(_PREFIX):].encode("ascii"))
    nonce, ct = raw[:_NONCE_BYTES], raw[_NONCE_BYTES:]
    aesgcm = AESGCM(_key())
    return aesgcm.decrypt(nonce, ct, None).decode("utf-8")


def mask_secret(value: str | None, visible: int = 4) -> str:
    """Return a masked representation for display, e.g. ``LTAI************abcd``."""
    if not value:
        return ""
    plain = decrypt(value) if value.startswith(_PREFIX) else value
    return mask_plaintext(plain, visible)


def mask_plaintext(plain: str | None, visible: int = 4) -> str:
    if not plain:
        return ""
    if len(plain) <= visible * 2:
        return "*" * len(plain)
    return f"{plain[:visible]}{'*' * 8}{plain[-visible:]}"
