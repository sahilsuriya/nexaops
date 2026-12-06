import hashlib
import hmac
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=_N, r=_R, p=_P)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except ValueError:
        return False


def password_policy_errors(password: str) -> list[str]:
    errors = []
    if len(password) < 10:
        errors.append("at least 10 characters")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errors.append("letters and digits")
    return errors


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def _encode(payload: dict, ttl: timedelta) -> str:
    now = datetime.now(UTC)
    body = {**payload, "iat": now, "exp": now + ttl}
    return jwt.encode(body, get_settings().secret_key, algorithm="HS256")


def create_access_token(user_id: str, tenant_id: str) -> str:
    s = get_settings()
    return _encode({"sub": user_id, "tid": tenant_id, "typ": "access"}, timedelta(minutes=s.access_token_minutes))


def create_refresh_token(user_id: str, tenant_id: str) -> tuple[str, str]:
    s = get_settings()
    jti = str(uuid.uuid4())
    token = _encode(
        {"sub": user_id, "tid": tenant_id, "typ": "refresh", "jti": jti}, timedelta(days=s.refresh_token_days)
    )
    return token, jti


def decode_token(token: str, expected_type: str) -> dict:
    payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    if payload.get("typ") != expected_type:
        raise jwt.InvalidTokenError("wrong token type")
    return payload
