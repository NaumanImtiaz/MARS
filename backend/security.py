import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = os.getenv("FERNET_SECRET_KEY")
    if not key:
        raise RuntimeError("FERNET_SECRET_KEY must be configured before encrypting broker credentials.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError("FERNET_SECRET_KEY must be a valid Fernet key.") from exc


def encrypt_secret(value: str) -> str:
    if not value:
        raise ValueError("Secret value cannot be empty.")
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    if not value:
        raise ValueError("Encrypted secret cannot be empty.")
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError) as exc:
        raise ValueError("Unable to decrypt secret; verify the ciphertext and FERNET_SECRET_KEY.") from exc
