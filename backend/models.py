from sqlalchemy import Integer, String, Text, DateTime, Identity, func, ForeignKey, CheckConstraint
from sqlalchemy import UniqueConstraint, ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
from backend.database import Base

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer, Identity(always=True), primary_key=True
    )

    username: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )

    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reset_digest: Mapped[str | None] = mapped_column(String(64))
    reset_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_digest: Mapped[str | None] = mapped_column(String(64))
    verification_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    factor_secret: Mapped[str | None] = mapped_column(Text)
    factor_counter: Mapped[int | None] = mapped_column(Integer)
    backup_digests: Mapped[str | None] = mapped_column(Text)

    session_version: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)

    password_hash: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True
    )

class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(
        Integer, Identity(always=True), primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True
    )


class License(Base):
    __tablename__ = "licenses"

    __table_args__ = (
    CheckConstraint(
        "status IN ('active', 'revoked', 'suspended')"
    ),
    UniqueConstraint(
        "id",
        "application_id",
        name="uq_licenses_id_application"
    ),
)

    id: Mapped[int] = mapped_column(
        Integer, Identity(always=True), primary_key=True
    )

    application_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("applications.id"),
        nullable=False
    )

    license_key_hash: Mapped[str] = mapped_column(
        Text, unique=True, nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False,
        server_default="active"
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True
    )

class Entitlement(Base):
    __tablename__ = "entitlements"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "code",
            name="uq_entitlements_application_code"
        ),
        UniqueConstraint(
            "id",
            "application_id",
            name="uq_entitlements_id_application"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        Identity(always=True),
        primary_key=True
    )

    application_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("applications.id"),
        nullable=False
    )

    code: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

class LicenseEntitlement(Base):
    __tablename__ = "license_entitlements"

    __table_args__ = (
        ForeignKeyConstraint(
            ["license_id", "application_id"],
            ["licenses.id", "licenses.application_id"],
            name="fk_le_license_application",
            ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["entitlement_id", "application_id"],
            ["entitlements.id", "entitlements.application_id"],
            name="fk_le_entitlement_application",
            ondelete="CASCADE"
        ),
    )

    license_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    entitlement_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    application_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


class LoginSession(Base):
    __tablename__ = "login_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    device: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
