"""Credential encryption/decryption service for secure storage."""
from __future__ import annotations

import base64
import os
from typing import Optional

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.core.config import settings


class CredentialEncryptionService:
    """Encrypts and decrypts SSH credentials using AES-256."""

    def __init__(self, master_key: Optional[str] = None):
        """Initialize encryption service.

        Args:
            master_key: Master encryption key (from env or config).
                       If None, falls back to CREDENTIAL_MASTER_KEY, then
                       AES_SECRET_KEY (env or settings). If none of these
                       resolve to a non-empty value a ``RuntimeError`` is
                       raised — there is deliberately no insecure built-in
                       default, since that would let real credentials be
                       encrypted under a publicly known key.
        """
        self.master_key = (
            master_key
            or settings.credential_master_key
            or os.getenv("CREDENTIAL_MASTER_KEY")
            or os.getenv("AES_SECRET_KEY")
            or settings.aes_secret_key
        )
        if not self.master_key:
            raise RuntimeError(
                "Credential encryption key is not configured. Set "
                "CREDENTIAL_MASTER_KEY (preferred) or AES_SECRET_KEY in the "
                "environment before using credential encryption."
            )
        self._cipher = self._initialize_cipher()

    def _initialize_cipher(self) -> Fernet:
        """Initialize Fernet cipher from master key."""
        # Derive a key from master key using PBKDF2
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"opspilot_v3",
            iterations=100000,
        )
        key_material = kdf.derive(self.master_key.encode())
        # Fernet expects base64-encoded 32-byte key
        key_b64 = base64.urlsafe_b64encode(key_material)
        return Fernet(key_b64)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext credential.

        Args:
            plaintext: Password or private key in plaintext

        Returns:
            Encrypted credential (base64-encoded)
        """
        ciphertext = self._cipher.encrypt(plaintext.encode())
        return base64.b64encode(ciphertext).decode()

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt encrypted credential.

        Args:
            ciphertext: Encrypted credential (base64-encoded)

        Returns:
            Decrypted plaintext credential

        Raises:
            cryptography.fernet.InvalidToken: If decryption fails (wrong key or corrupted data)
        """
        try:
            encrypted_data = base64.b64decode(ciphertext.encode())
            plaintext = self._cipher.decrypt(encrypted_data)
            return plaintext.decode()
        except Exception as exc:
            raise ValueError(f"Failed to decrypt credential: {exc}")

    def rotate_key(self, new_master_key: str) -> dict[str, list[tuple[int, str]]]:
        """Re-encrypt all credentials with new master key.

        This should be called when rotating master keys.
        Returns mapping of credential_ids to new encrypted values.

        Args:
            new_master_key: New master key

        Returns:
            Dict with credential_id -> new encrypted value pairs
        """
        # This would be called from a migration task
        # For now, just return empty dict (to be implemented with DB access)
        return {}
