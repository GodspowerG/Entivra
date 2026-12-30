from pydantic import BaseModel, EmailStr, Field
from pydantic import ConfigDict
from datetime import datetime
from typing import Literal
from pydantic import AwareDatetime

class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=50)
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)

class ApplicationCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str = Field(min_length=1, max_length=100)
    description: str | None = None

class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str | None
    created_at: datetime | None

class ApplicationUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    description: str | None = None

class LicenseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_at: AwareDatetime | None = None


class LicenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    status: Literal["active", "suspended", "revoked"]
    expires_at: datetime | None
    created_at: datetime | None


class LicenseCreateResponse(LicenseResponse):
    license_key: str


class LicenseVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: int = Field(gt=0)
    license_key: str = Field(min_length=1, max_length=128)


class LicenseStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "suspended", "revoked"]


class LicenseVerifyResponse(BaseModel):
    valid: bool
    message: str


class EntitlementCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    code: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$"
    )
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class EntitlementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    code: str
    name: str
    description: str | None
    created_at: datetime


class EntitlementUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )
    description: str | None = None


class LicenseEntitlementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entitlement_id: int = Field(gt=0)


class LicenseEntitlementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    license_id: int
    entitlement_id: int
    application_id: int
    created_at: datetime

class EntitlementVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: int = Field(gt=0)

    license_key: str = Field(
        min_length=1,
        max_length=128
    )

    entitlement_code: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$"
    )


class EntitlementVerifyResponse(BaseModel):
    authorized: bool
    message: str
