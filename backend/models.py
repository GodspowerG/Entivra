from sqlalchemy import Integer, String, Text, DateTime, Identity, func, ForeignKey, CheckConstraint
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
