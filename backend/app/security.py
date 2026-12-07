import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet

from .config import get_settings


@lru_cache
def cipher() -> Fernet:
    settings = get_settings()
    key = settings.token_encryption_key
    if not key:
        if settings.app_env == "production":
            raise RuntimeError("TOKEN_ENCRYPTION_KEY is required in production")
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.app_secret_key.encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt_token(value: str | None) -> str | None:
    return cipher().encrypt(value.encode()).decode() if value else None


def decrypt_token(value: str | None) -> str | None:
    return cipher().decrypt(value.encode()).decode() if value else None


def sanitize_email_html(value: str) -> str:
    import bleach
    return bleach.clean(value, tags=["p", "br", "div", "span", "strong", "em", "b", "i", "u", "ul", "ol", "li", "blockquote", "a", "table", "thead", "tbody", "tr", "th", "td"], attributes={"a": ["href", "title"]}, protocols=["http", "https", "mailto"], strip=True)

