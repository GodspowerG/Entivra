"""Password recovery using a verified address and a single-use email code."""
from datetime import datetime, timedelta, timezone
import logging
import os
import secrets

from fastapi import BackgroundTasks, HTTPException, Response
from pydantic import EmailStr, Field, field_validator
from sqlalchemy import or_, select, update

from backend import verification
from backend.models import User
from backend.schemas import InputModel
from backend.security import hash_password


class RecoveryRequest(InputModel):
    email: EmailStr = Field(max_length=255)


class RecoveryConfirm(RecoveryRequest):
    code: str = Field(pattern=r"^[a-fA-F0-9]{20}$", repr=False)
    new_password: str = Field(min_length=8, max_length=128, repr=False)

    @field_validator("new_password")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Blank password")
        return value


def deliver(address, code):
    try:
        verification.send_message(
            address, "Reset your Entivra password",
            f"Enter {code} in the Entivra password reset form within 15 minutes. "
            "Do not share this code. If you did not request a reset, ignore this email."
        )
    except HTTPException:
        logging.getLogger(__name__).warning("Password reset delivery failed")


def request_code(address, db, tasks: BackgroundTasks):
    if not os.getenv("RESEND_API_KEY") or not os.getenv("ENTIVRA_EMAIL_FROM"):
        raise HTTPException(503, "Password recovery is unavailable.")
    now = datetime.now(timezone.utc)
    code = secrets.token_hex(10).upper()
    result = db.execute(
        update(User).where(
            User.email == address, User.email_verified_at.is_not(None),
            or_(User.reset_expires.is_(None), User.reset_expires <= now + timedelta(minutes=14)),
        ).values(reset_digest=verification.digest(address, code),
                 reset_expires=now + timedelta(minutes=15))
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if result.rowcount == 1:
        tasks.add_task(deliver, address, code)
    # Unknown addresses, unverified accounts and cooldowns get the same response.
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


def reset(request, db):
    conditions = (
        User.email == request.email, User.email_verified_at.is_not(None),
        User.reset_digest == verification.digest(request.email, request.code),
    )
    invalid = HTTPException(400, "Invalid or expired reset code.")
    if db.scalar(select(User.id).where(*conditions, User.reset_expires > datetime.now(timezone.utc))) is None:
        raise invalid
    password_hash = hash_password(request.new_password)
    # Recheck at write time so concurrent requests cannot reuse a code.
    result = db.execute(
        update(User).where(*conditions, User.reset_expires > datetime.now(timezone.utc))
        .values(password_hash=password_hash, session_version=User.session_version + 1,
                reset_digest=None, reset_expires=None)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise invalid
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
