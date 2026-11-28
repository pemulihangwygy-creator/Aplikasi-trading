import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
from cryptography.fernet import Fernet

from app.core.config import settings


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, digest_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(subject: str, extra: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


class EncryptedVault:
    """Fernet AES-128-CBC + HMAC-SHA256 encrypted credential vault for Exchange API keys."""

    def __init__(self, key_override: str | None = None) -> None:
        raw_key = key_override if key_override is not None else settings.VAULT_MASTER_KEY
        if raw_key:
            try:
                Fernet(raw_key.encode("utf-8"))
                self._fernet_key = raw_key.encode("utf-8")
            except Exception:
                digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
                self._fernet_key = base64.urlsafe_b64encode(digest)
        else:
            key_path = Path(settings.DATA_DIR) / ".vault_key"
            key_path.parent.mkdir(parents=True, exist_ok=True)
            if key_path.exists():
                self._fernet_key = key_path.read_bytes().strip()
            else:
                self._fernet_key = Fernet.generate_key()
                key_path.write_bytes(self._fernet_key)
                try:
                    os.chmod(key_path, 0o600)
                except OSError:
                    pass
        self._fernet = Fernet(self._fernet_key)

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")


vault = EncryptedVault()


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}{'*' * (len(value) - 8)}{value[-4:]}"
