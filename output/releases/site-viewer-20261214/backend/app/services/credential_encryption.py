"""Credential encryption/decryption service for secure storage."""
from __future__ import annotations

import base64
import os
from typing import Optional

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.operations import OpsHostCredential, OpsSharedSshCredential

_DEVELOPMENT_ENVS = {"dev", "development", "local", "test", "testing", "ci"}
_LEGACY_SALT = b"opspilot_v3"
_SALT_BYTES = 16
_KDF_ITERATIONS = 100000
_FORMAT_VERSION = "v2"


class CredentialEncryptionService:
    """Encrypts and decrypts SSH credentials using AES-256."""

    def __init__(self, master_key: Optional[str] = None):
        """Initialize encryption service.

        Args:
            master_key: Master encryption key (from env or config).
                       If None, uses CREDENTIAL_MASTER_KEY. Development and
                       test environments may use the legacy AES_SECRET_KEY for
                       local fixture compatibility. If none of these
                       resolve to a non-empty value a ``RuntimeError`` is
                       raised — there is deliberately no insecure built-in
                       default, since that would let real credentials be
                       encrypted under a publicly known key.
        """
        explicit_key = master_key or settings.credential_master_key or os.getenv("CREDENTIAL_MASTER_KEY")
        self.master_key = explicit_key
        if not self.master_key and settings.app_env.lower() in _DEVELOPMENT_ENVS:
            # Old local fixtures may only define AES_SECRET_KEY.  This fallback
            # never applies to an externally served environment.
            self.master_key = os.getenv("AES_SECRET_KEY") or settings.aes_secret_key
        if not self.master_key:
            raise RuntimeError(
                "Credential encryption key is not configured. Set "
                "CREDENTIAL_MASTER_KEY before using credential encryption."
            )
        # Existing records used this fixed-salt derivation.  Keep it only for
        # decrypting those records while new records get an independent salt.
        self._legacy_cipher = self._initialize_cipher(_LEGACY_SALT)

    def _initialize_cipher(self, salt: bytes) -> Fernet:
        """Derive a Fernet cipher for one persisted PBKDF2 salt."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=_KDF_ITERATIONS,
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
            Versioned encrypted credential.  ``v2.<salt>.<token>`` stores a
            cryptographically random PBKDF2 salt beside the Fernet token.
        """
        salt = os.urandom(_SALT_BYTES)
        token = self._initialize_cipher(salt).encrypt(plaintext.encode()).decode("ascii")
        encoded_salt = base64.urlsafe_b64encode(salt).decode("ascii")
        return f"{_FORMAT_VERSION}.{encoded_salt}.{token}"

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
            version, separator, payload = ciphertext.partition(".")
            if version == _FORMAT_VERSION and separator:
                encoded_salt, separator, token = payload.partition(".")
                if not separator:
                    raise ValueError("invalid credential v2 format")
                salt = base64.b64decode(encoded_salt.encode("ascii"), altchars=b"-_")
                if len(salt) != _SALT_BYTES:
                    raise ValueError("invalid credential v2 salt")
                plaintext = self._initialize_cipher(salt).decrypt(token.encode("ascii"))
            else:
                # Compatibility with the former base64(Fernet-token) layout.
                encrypted_data = base64.b64decode(ciphertext.encode())
                plaintext = self._legacy_cipher.decrypt(encrypted_data)
            return plaintext.decode()
        except Exception as exc:
            raise ValueError(f"Failed to decrypt credential: {exc}")

    def rotate_key(self, new_master_key: str, db: Session) -> dict[str, list[tuple[int, str]]]:
        """Re-encrypt all SSH credential fields inside the caller's transaction.

        There is intentionally no HTTP endpoint for this operation.  The
        caller supplies a reviewed database session and must update the runtime
        ``CREDENTIAL_MASTER_KEY`` only after committing the returned changes.
        Both password and private-key fields are staged before any ORM object is
        changed, so an unreadable legacy record leaves every row untouched.
        """
        if not isinstance(new_master_key, str) or not new_master_key.strip():
            raise ValueError("new credential master key must not be empty")
        if new_master_key == self.master_key:
            raise ValueError("new credential master key must differ from the current key")

        replacement = CredentialEncryptionService(master_key=new_master_key)
        with db.begin_nested():
            credentials = db.execute(
                select(OpsHostCredential).order_by(OpsHostCredential.id).with_for_update()
            ).scalars().all()
            shared = db.scalars(select(OpsSharedSshCredential).order_by(OpsSharedSshCredential.id).with_for_update()).all()
            staged = []
            for credential in [*credentials, *shared]:
                password = self.decrypt(credential.password_encrypted) if credential.password_encrypted else None
                private_key = self.decrypt(credential.private_key_encrypted) if credential.private_key_encrypted else None
                fields: list[str] = []
                if password is not None:
                    fields.append("password_encrypted")
                if private_key is not None:
                    fields.append("private_key_encrypted")
                staged.append((credential, password, private_key, fields))

            changed: list[tuple[int, str]] = []
            shared_changed: list[tuple[int, str]] = []
            for credential, password, private_key, fields in staged:
                if password is not None:
                    credential.password_encrypted = replacement.encrypt(password)
                if private_key is not None:
                    credential.private_key_encrypted = replacement.encrypt(private_key)
                target = shared_changed if isinstance(credential, OpsSharedSshCredential) else changed
                target.extend((credential.id, field) for field in fields)
            db.flush()

        result = {"ops_host_credentials": changed}
        if shared_changed:
            result["ops_shared_ssh_credentials"] = shared_changed
        return result
