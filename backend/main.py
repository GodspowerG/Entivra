from fastapi import FastAPI, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError
import jwt

from backend.database import get_db
from backend.models import User, Application, License
from backend.schemas import (
    RegisterRequest,
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    LicenseCreate,
    LicenseCreateResponse,
    LicenseResponse,
    LicenseVerifyRequest,
    LicenseVerifyResponse,
    LicenseStatusUpdate
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from backend.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    generate_license_key,
    hash_license_key
)


class LoginRequest(BaseModel):
    username: str
    password: str


app = FastAPI(
    title="Entivra API",
    description="Authentication and software licensing platform for developers.",
    version="0.1.0"
)
security = HTTPBearer(auto_error=False)

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=401,
        detail="Invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None:
        raise credentials_exception

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])

        if user_id <= 0:
            raise credentials_exception

    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_exception

    user = db.get(User, user_id)

    if user is None:
        raise credentials_exception

    return user

@app.get("/")
def home():
    return{"message": "Welcome to Entivra"}

@app.get("/status")
def status():
    return{"status": "Online", "application": "Entivra"}

@app.post(
    "/licenses/verify",
    response_model=LicenseVerifyResponse
)
def verify_license(
    request: LicenseVerifyRequest,
    db: Session = Depends(get_db)
):
    key_hash = hash_license_key(
        request.license_key
    )

    license_record = db.scalar(
        select(License).where(
            License.license_key_hash == key_hash,
            License.application_id == request.application_id
        )
    )

    if license_record is None:
        return LicenseVerifyResponse(
            valid=False,
            message="License is invalid"
        )

    if license_record.status != "active":
        return LicenseVerifyResponse(
            valid=False,
            message="License is invalid"
        )

    if (
        license_record.expires_at is not None
        and license_record.expires_at <= datetime.now(timezone.utc)
    ):
        return LicenseVerifyResponse(
            valid=False,
            message="License is invalid"
        )

    return LicenseVerifyResponse(
        valid=True,
        message="License is valid"
    )

@app.post("/login")
def login(
    request: LoginRequest,
    response: Response,
    db: Session = Depends(get_db)
):

    user = db.scalar(
        select(User).where(User.username == request.username)
    )

    if user is None or not verify_password(
        request.password, user.password_hash
    ):
        raise HTTPException(
            status_code= 401,
            detail="Invalid username or password"
        )
    access_token = create_access_token(user.id)
    response.headers["Cache-Control"] = "no-store"

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@app.post("/register", status_code=201)
def register(request: RegisterRequest, db: Session = Depends(get_db)):

    existing_user = db.scalar(
        select(User).where(
            (User.username == request.username) |
            (User.email == request.email)
        )
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Username or email already exists"
        )

    new_user = User(
        username=request.username,
        email=request.email,
        password_hash=hash_password(request.password)
    )

    db.add(new_user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Registration conflicts with existing data"
        )

    db.refresh(new_user)

    return {
        "message": "User registered successfully",
        "user_id": new_user.id,
        "username": new_user.username,
        "email": new_user.email
    } 

@app.get("/me")
def get_profile(
    current_user: User = Depends(get_current_user)
):
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "created_at": current_user.created_at
    }

@app.post(
    "/applications",
    response_model=ApplicationResponse,
    status_code=201
)
def create_application(
    request: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    new_application = Application(
        user_id=current_user.id,
        name=request.name,
        description=request.description
    )

    db.add(new_application)
    db.commit()
    db.refresh(new_application)

    return new_application


@app.get(
    "/applications/{application_id}",
    response_model=ApplicationResponse
)
def get_application(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    application = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == current_user.id
        )
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    return application

@app.get(
    "/applications",
    response_model=list[ApplicationResponse]
)
def get_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    applications = db.scalars(
        select(Application).where(
            Application.user_id == current_user.id
        )
    ).all()

    return applications

@app.patch(
    "/applications/{application_id}",
    response_model=ApplicationResponse
)
def update_application(
    application_id: int,
    request: ApplicationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    application = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == current_user.id
        )
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    update_data = request.model_dump(exclude_unset=True)

    if "name" in update_data and update_data["name"] is None:
        raise HTTPException(
            status_code=422,
            detail="Application name cannot be null"
        )

    for field, value in update_data.items():
        setattr(application, field, value)

    db.commit()
    db.refresh(application)

    return application

@app.delete(
    "/applications/{application_id}",
    status_code=204
)
def delete_application(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    application = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == current_user.id
        )
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    db.delete(application)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Application has dependent records"
        )

    return Response(status_code=204)

@app.post(
    "/applications/{application_id}/licenses",
    response_model=LicenseCreateResponse,
    status_code=201
)
def create_license(
    application_id: int,
    request: LicenseCreate,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    application = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == current_user.id
        )
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    if (
        request.expires_at is not None
        and request.expires_at <= datetime.now(timezone.utc)
    ):
        raise HTTPException(
            status_code=422,
            detail="Expiration date must be in the future"
        )

    license_key = generate_license_key()

    new_license = License(
        application_id=application.id,
        license_key_hash=hash_license_key(license_key),
        status="active",
        expires_at=request.expires_at
    )

    db.add(new_license)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="License creation conflict"
        )

    db.refresh(new_license)
    response.headers["Cache-Control"] = "no-store"

    return LicenseCreateResponse(
        id=new_license.id,
        application_id=new_license.application_id,
        status=new_license.status,
        expires_at=new_license.expires_at,
        created_at=new_license.created_at,
        license_key=license_key
    )

@app.get(
    "/applications/{application_id}/licenses",
    response_model=list[LicenseResponse]
)
def get_licenses(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    application = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == current_user.id
        )
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    licenses = db.scalars(
        select(License).where(
            License.application_id == application.id
        ).order_by(License.id.desc())
    ).all()

    return licenses

@app.get(
    "/applications/{application_id}/licenses/{license_id}",
    response_model=LicenseResponse
)
def get_license(
    application_id: int,
    license_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    license_record = db.scalar(
        select(License)
        .join(
            Application,
            License.application_id == Application.id
        )
        .where(
            License.id == license_id,
            License.application_id == application_id,
            Application.user_id == current_user.id
        )
    )

    if license_record is None:
        raise HTTPException(
            status_code=404,
            detail="License not found"
        )

    return license_record

@app.patch(
    "/applications/{application_id}/licenses/{license_id}/status",
    response_model=LicenseResponse
)
def update_license_status(
    application_id: int,
    license_id: int,
    request: LicenseStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    license_record = db.scalar(
        select(License)
        .join(
            Application,
            License.application_id == Application.id
        )
        .where(
            License.id == license_id,
            License.application_id == application_id,
            Application.user_id == current_user.id
        )
        .with_for_update(of=License)
    )

    if license_record is None:
        raise HTTPException(
            status_code=404,
            detail="License not found"
        )

    if (
        license_record.status == "revoked"
        and request.status != "revoked"
    ):
        raise HTTPException(
            status_code=409,
            detail="Revoked licenses cannot be reactivated or suspended"
        )

    license_record.status = request.status

    db.commit()
    db.refresh(license_record)

    return license_record