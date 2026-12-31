from pwdlib import PasswordHash
import os
import secrets
import hashlib
import jwt
from time import time
from dotenv import load_dotenv

load_dotenv()
password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hasher.verify(password, hashed_password)


JWT_ISSUER = "entivra"
JWT_AUDIENCE = "entivra-api"


def _token_config():
    algorithm = os.environ["JWT_ALGORITHM"]
    key = os.environ["JWT_SECRET_KEY"]
    minutes = int(os.environ["JWT_ACCESS_TOKEN_EXPIRE_MINUTES"])
    if algorithm != "HS256":
        raise ValueError("JWT_ALGORITHM must be HS256")
    if len(key.strip().encode("utf-8")) < 32:
        raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes")
    if not 1 <= minutes <= 60:
        raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 60")
    return key, algorithm, minutes * 60


JWT_SECRET_KEY, JWT_ALGORITHM, TOKEN_SECONDS = _token_config()


def create_access_token(user_id: int, session_version: int = 0) -> str:
    now = int(time())
    payload = {
        "sub": str(user_id),
        "session_version": session_version,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "exp": now + TOKEN_SECONDS,
        "jti": secrets.token_urlsafe(24),
        "token_use": "access",
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={
                "strict_aud": True,
                "require": ["session_version", "sub", "iss", "aud", "iat", "exp", "jti", "token_use"],
            },
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise jwt.InvalidTokenError("Invalid claim format") from exc

    issued, expires = payload["iat"], payload["exp"]
    subject = payload["sub"]
    if (
        payload["token_use"] != "access"
        or type(payload["session_version"]) is not int
        or payload["session_version"] < 0
        or not isinstance(payload["jti"], str) or len(payload["jti"]) != 32
        or type(issued) is not int
        or type(expires) is not int
        or not 0 < expires - issued <= TOKEN_SECONDS
        or not 1 <= len(subject) <= 10
        or not subject.isascii()
        or not subject.isdigit()
        or subject.startswith("0")
        or int(subject) > 2147483647
    ):
        raise jwt.InvalidTokenError("Invalid access token claims")
    return payload


def generate_license_key() -> str:
    return "ENT-" + secrets.token_urlsafe(32)


def hash_license_key(license_key: str) -> str:
    return hashlib.sha256(
        license_key.encode("utf-8")
    ).hexdigest()
