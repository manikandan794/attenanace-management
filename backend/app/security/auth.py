"""
Password hashing and JWT issuance/verification.

Passwords: passlib's bcrypt scheme (section 6/7 - never plaintext, never a
weak hash).
Tokens: JWT (HS256) carrying subject type (admin/student), subject id, and
hostel_id, so every downstream request can be scoped without a DB hit on
every single call (the hostel_id is still re-validated against the DB
record where it matters, e.g. before a write).
"""
from datetime import datetime, timedelta
from typing import Optional

import bcrypt
from jose import jwt, JWTError

from app.config import get_settings

settings = get_settings()

# Using the `bcrypt` library directly rather than passlib's CryptContext:
# passlib 1.7.x probes bcrypt internals (`__about__`) that newer bcrypt
# releases removed, which breaks hashing outright. Calling bcrypt
# directly avoids that fragile compatibility shim entirely.
_BCRYPT_ROUNDS = 12


def hash_password(plain_password: str) -> str:
    password_bytes = plain_password.encode("utf-8")[:72]  # bcrypt's own hard limit
    salt = bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    password_bytes = plain_password.encode("utf-8")[:72]
    try:
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except ValueError:
        return False


import uuid


def create_access_token(*, subject_type: str, subject_id: int, hostel_id: int,
                         extra_claims: Optional[dict] = None,
                         expires_minutes: Optional[int] = None) -> str:
    expire = datetime.utcnow() + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub_type": subject_type,   # "admin" | "student"
        "sub_id": subject_id,
        "hostel_id": hostel_id,
        "type": "access",
        "jti": uuid.uuid4().hex[:16],
        "exp": expire,
        "iat": datetime.utcnow(),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(*, subject_type: str, subject_id: int, hostel_id: int,
                          extra_claims: Optional[dict] = None,
                          expires_minutes: Optional[int] = None) -> str:
    expire = datetime.utcnow() + timedelta(
        minutes=expires_minutes or settings.REFRESH_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub_type": subject_type,   # "admin" | "student"
        "sub_id": subject_id,
        "hostel_id": hostel_id,
        "type": "refresh",
        "jti": uuid.uuid4().hex[:16],
        "exp": expire,
        "iat": datetime.utcnow(),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Raises jose.JWTError on invalid/expired token - caller converts to 401."""
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


class TokenError(Exception):
    pass
