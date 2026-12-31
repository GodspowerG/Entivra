"""Authenticator enrollment, single-use proofs and owner-authorized account removal."""
import base64
import hashlib
import json
import os
import secrets

import pyotp
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Response
from pydantic import Field
from qrcode.image.svg import SvgPathImage
from sqlalchemy import delete, select

from backend.models import Application, License, Entitlement, LicenseEntitlement, User
from backend.schemas import InputModel
from backend.security import verify_password


class PasswordProof(InputModel):
    password: str = Field(min_length=1, max_length=128, repr=False)


class Enrollment(InputModel):
    setup: str = Field(max_length=2048, repr=False)
    code: str = Field(pattern=r"^[0-9]{6}$", repr=False)


class FactorProof(PasswordProof):
    code: str = Field(min_length=1, max_length=32, repr=False)


class DeleteAccount(PasswordProof):
    confirmation: str = Field(max_length=60)
    code: str | None = Field(default=None, max_length=32, repr=False)


def configured():
    return len(os.getenv("ENTIVRA_FACTOR_KEY", "").strip()) >= 32


def cipher():
    key = os.getenv("ENTIVRA_FACTOR_KEY", "").strip()
    if len(key) < 32:
        raise HTTPException(503, "Authenticator setup unavailable.")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def lock_user(db, user):
    # Serialize changes and code consumption against the current account version.
    version = user.session_version
    row = db.scalar(select(User).where(User.id == user.id).with_for_update()
                    .execution_options(populate_existing=True))
    if row is None or row.session_version != version:
        raise HTTPException(401, "Sign in again.")
    return row


def counter(secret, code):
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    try:
        return pyotp.TOTP(secret).verify_and_get_timecode(code, valid_window=1)
    except pyotp.exceptions.OTPVerificationError:
        return None


def consume(user, code):
    """Caller locks the account row and commits only after success."""
    if not user.factor_secret or not code:
        return False
    if len(code) != 6:
        codes = json.loads(user.backup_digests or "[]")
        value = digest(code.strip().upper())
        if value not in codes:
            return False
        codes.remove(value)
        user.backup_digests = json.dumps(codes)
        return True
    try:
        seed = cipher().decrypt(user.factor_secret.encode()).decode()
    except InvalidToken:
        raise HTTPException(503, "Authenticator unavailable.") from None
    step = counter(seed, code)
    if step is None or (user.factor_counter is not None and step <= user.factor_counter):
        return False
    user.factor_counter = step
    return True


def begin(user, session_id, proof):
    if not verify_password(proof.password, user.password_hash):
        raise HTTPException(403, "Check your password.")
    if user.factor_secret:
        raise HTTPException(409, "Already enabled.")
    seed = pyotp.random_base32()
    setup = cipher().encrypt(json.dumps([user.id, session_id, user.session_version, seed]).encode())
    uri = pyotp.TOTP(seed).provisioning_uri(name=user.username, issuer_name="Entivra")
    svg = qrcode.make(uri, image_factory=SvgPathImage).to_string()
    return {"setup": setup.decode(), "secret": seed, "qr": base64.b64encode(svg).decode()}


def invalidate(user):
    user.session_version += 1
    user.reset_digest = user.reset_expires = None


def enable(db, user, session_id, enrollment):
    try:
        uid, sid, version, seed = json.loads(cipher().decrypt(enrollment.setup.encode(), ttl=600))
    except (InvalidToken, ValueError, TypeError):
        raise HTTPException(400, "Restart setup.") from None
    if (uid, sid, version) != (user.id, session_id, user.session_version):
        raise HTTPException(400, "Restart setup.")
    user = lock_user(db, user)
    if user.factor_secret:
        raise HTTPException(409, "Already enabled.")
    step = counter(seed, enrollment.code)
    if step is None:
        raise HTTPException(403, "Check your authenticator code.")
    codes = [secrets.token_hex(10).upper() for _ in range(8)]
    user.factor_secret = cipher().encrypt(seed.encode()).decode()
    user.factor_counter = step
    user.backup_digests = json.dumps([digest(code) for code in codes])
    invalidate(user)
    db.commit()
    return {"backup_codes": codes}


def authorize(db, user, proof):
    if not verify_password(proof.password, user.password_hash):
        raise HTTPException(403, "Check your credentials.")
    user = lock_user(db, user)
    if user.factor_secret and not consume(user, proof.code):
        raise HTTPException(403, "Check your credentials.")
    return user


def disable(db, user, proof):
    user = authorize(db, user, proof)
    if not user.factor_secret:
        raise HTTPException(409, "Already disabled.")
    user.factor_secret = user.factor_counter = user.backup_digests = None
    invalidate(user)
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


def remove_account(db, user, proof):
    if proof.confirmation != "DELETE " + user.username:
        raise HTTPException(400, "Confirmation does not match.")
    user = authorize(db, user, proof)
    owned = select(Application.id).where(Application.user_id == user.id)
    for model in (LicenseEntitlement, License, Entitlement):
        db.execute(delete(model).where(model.application_id.in_(owned))
                   .execution_options(synchronize_session=False))
    db.execute(delete(Application).where(Application.user_id == user.id))
    db.delete(user)  # login_sessions has ON DELETE CASCADE.
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
