"""Email ownership checks for the signed-in account."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import secrets
from urllib.request import Request, urlopen

from fastapi import HTTPException, Response
from pydantic import Field
from sqlalchemy import or_, update

from backend.models import User
from backend.schemas import InputModel


class EmailCode(InputModel):
    code: str = Field(pattern=r"^[A-Fa-f0-9]{12}$", repr=False)


def configured():
    return bool(os.getenv("RESEND_API_KEY", "").strip() and os.getenv("ENTIVRA_EMAIL_FROM", "").strip())


def send_code(address, code):
    send_message(address, "Verify your Entivra email",
                 f"Enter {code} in Entivra under Account. It expires in 15 minutes. "
                 "If you did not request this code, ignore this email. Do not share the code.")


def send_message(address, subject, text):
    key = os.getenv("RESEND_API_KEY")
    sender = os.getenv("ENTIVRA_EMAIL_FROM")
    if not key or not sender:
        raise HTTPException(503, "Verification email is unavailable.")
    body = json.dumps({
        "from": sender, "to": [address], "subject": subject, "text": text
    }).encode()
    request = Request("https://api.resend.com/emails", data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json",
        "User-Agent": "Entivra/1.0",
    })
    try:
        with urlopen(request, timeout=8) as result:
            if not json.load(result).get("id"):
                raise ValueError("Missing message ID")
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Verification email is unavailable.") from exc


def digest(email, code):
    return hashlib.sha256(f"{email}\0{code.upper()}".encode()).hexdigest()


def request_code(user, db):
    if not configured():
        raise HTTPException(503, "Verification email is unavailable.")
    if user.email_verified_at:
        raise HTTPException(409, "Already verified.")
    now = datetime.now(timezone.utc)
    code = secrets.token_hex(6).upper()
    address = user.email
    result = db.execute(
        update(User).where(
            User.id == user.id, User.email == address, User.email_verified_at.is_(None),
            or_(User.verification_expires.is_(None),
                User.verification_expires <= now + timedelta(minutes=14))
        ).values(verification_digest=digest(address, code),
                 verification_expires=now + timedelta(minutes=15))
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if not result.rowcount:
        raise HTTPException(429, "Wait before resending.", headers={"Retry-After": "60"})
    # Release the database connection before contacting the mail provider.
    send_code(address, code)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


def confirm_code(user, db, code):
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(User).where(
            User.id == user.id, User.email == user.email, User.email_verified_at.is_(None),
            User.verification_digest == digest(user.email, code),
            User.verification_expires > now,
        ).values(email_verified_at=now, verification_digest=None, verification_expires=None)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if not result.rowcount:
        raise HTTPException(400, "Invalid or expired code.")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
