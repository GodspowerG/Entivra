from pydantic import BaseModel, EmailStr, Field
from pydantic import ConfigDict, field_validator, model_validator
from datetime import datetime
from typing import Literal
from pydantic import AwareDatetime

class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def check_text(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Null characters are not allowed")
        return value


class UpdateModel(InputModel):
    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set or ("name" in self.model_fields_set and self.name is None):
            raise ValueError("Supply a change and a non-null name if included")
        return self


class LoginRequest(InputModel):
    code: str | None = Field(default=None, max_length=32, repr=False)
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(InputModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=50)
    email: EmailStr = Field(max_length=255)
    invite_code: str | None = Field(default=None, max_length=128, repr=False)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def check_username(cls, value):
        if value != value.strip() or not value.isprintable():
            raise ValueError("Invalid username")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value):
        if not value.strip():
            raise ValueError("Blank password")
        return value


class PasswordChange(InputModel):
    current_password: str = Field(min_length=1, max_length=128, repr=False)
    new_password: str = Field(min_length=8, max_length=128, repr=False)

    @field_validator("new_password")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Blank password")
        return value


class ApplicationCreate(InputModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)

class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str | None
    created_at: datetime | None

class ApplicationUpdate(UpdateModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    description: str | None = Field(default=None, max_length=2000)

class LicenseCreate(InputModel):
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


class LicenseVerifyRequest(InputModel):
    model_config = ConfigDict(extra="forbid")

    application_id: int = Field(strict=True, gt=0, le=2147483647)
    license_key: str = Field(min_length=1, max_length=128)


class LicenseStatusUpdate(InputModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "suspended", "revoked"]


class LicenseVerifyResponse(BaseModel):
    valid: bool
    message: str


class EntitlementCreate(InputModel):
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
    description: str | None = Field(default=None, max_length=2000)


class EntitlementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    code: str
    name: str
    description: str | None
    created_at: datetime


class EntitlementUpdate(UpdateModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )
    description: str | None = Field(default=None, max_length=2000)


class LicenseEntitlementCreate(InputModel):
    model_config = ConfigDict(extra="forbid")

    entitlement_id: int = Field(strict=True, gt=0, le=2147483647)


class LicenseEntitlementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    license_id: int
    entitlement_id: int
    application_id: int
    created_at: datetime

class EntitlementVerifyRequest(InputModel):
    model_config = ConfigDict(extra="forbid")

    application_id: int = Field(strict=True, gt=0, le=2147483647)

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


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]


class RegisterResponse(BaseModel):
    message: str
    user_id: int
    username: str
    email: str


class ProfileResponse(BaseModel):
    two_factor: bool
    email_verified: bool
    user_id: int
    username: str
    email: str
    created_at: datetime | None


class DashboardApplication(BaseModel):
    id: int
    name: str
    description: str | None
    licenses: int
    active: int
    entitlements: int
    assigned: int


class DashboardResponse(BaseModel):
    username: str
    applications: list[DashboardApplication]
