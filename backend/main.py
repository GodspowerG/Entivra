import os
import secrets
from pathlib import Path as FilePath
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from typing import Annotated
from fastapi import BackgroundTasks, Request, Path, FastAPI, Depends, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, func, update, delete
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from backend import factors, recovery, verification
from backend.audit import AuditMiddleware
import jwt

from backend.login_guard import LoginGuard
from backend.rate_limit import RateLimitMiddleware
from backend.database import get_db
from backend.models import (LoginSession, User,
    Application, 
    License,
    Entitlement,
    LicenseEntitlement
)
from backend.schemas import (
    PasswordChange,
    LoginRequest,
    LoginResponse,
    DashboardResponse,
    RegisterResponse,
    ProfileResponse,
    RegisterRequest,
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    LicenseCreate,
    LicenseCreateResponse,
    LicenseResponse,
    LicenseVerifyRequest,
    LicenseVerifyResponse,
    LicenseStatusUpdate,
    EntitlementCreate,
    EntitlementResponse,
    EntitlementUpdate,
    LicenseEntitlementCreate,
    LicenseEntitlementResponse,
    EntitlementVerifyRequest,
    EntitlementVerifyResponse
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


app = FastAPI(
    title="Entivra API",
    description="Authentication and software licensing platform for developers.",
    version="0.1.0"
)
FRONTEND = FilePath(__file__).resolve().parents[1] / "frontend"
app.mount("/ui", StaticFiles(directory=FRONTEND), name="ui")
app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuditMiddleware)
ResourceId = Annotated[int, Path(gt=0, le=2147483647)]
login_guard = LoginGuard()
security = HTTPBearer(auto_error=False)

# Keep password verification on both login paths.
_DUMMY_HASH = hash_password("unused-login-placeholder")


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request, exc):
    conflict = isinstance(exc, IntegrityError)
    return JSONResponse(
        status_code=409 if conflict else 503,
        content={"detail": "Data conflict" if conflict else "Database request failed"},
        headers={"Cache-Control": "no-store"},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    # Raw input and validation context may contain passwords or license keys.
    errors = [
        {
            "loc": error["loc"][:1] if error["type"] == "extra_forbidden" else error["loc"],
            "type": error["type"],
            "msg": "Invalid value",
        }
        for error in exc.errors()[:10]
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": errors},
        headers={"Cache-Control": "no-store"},
    )


def get_current_user(
    http: Request,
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

    user = db.scalar(select(User).join(LoginSession).where(
        User.id == user_id, LoginSession.id == payload["jti"],
        LoginSession.version == User.session_version,
        LoginSession.expires_at > datetime.now(timezone.utc)
    ))

    if user is None or user.session_version != payload["session_version"]:
        raise credentials_exception

    http.state.actor_id = user.id
    http.state.session_id = payload["jti"]
    return user

@app.get("/")
def home(request: Request, response: Response):
    if "text/html" in request.headers.get("accept", ""):
        return FileResponse(FRONTEND / "index.html", headers={"Vary": "Accept"})
    response.headers["Vary"] = "Accept"
    return {"message": "Welcome to Entivra"}

# An unset code allows public registration. Reject broken configuration at startup.
INVITE_CODE = os.getenv("ENTIVRA_INVITE_CODE")
if INVITE_CODE is not None and (
    not 16 <= len(INVITE_CODE) <= 128 or not INVITE_CODE.isascii()
    or not INVITE_CODE.isprintable() or " " in INVITE_CODE
):
    raise RuntimeError("ENTIVRA_INVITE_CODE must be 16–128 visible ASCII characters without spaces")


@app.get("/status")
def status():
    return {"status": "Online", "application": "Entivra", "invite_required": INVITE_CODE is not None,
            "email_configured": verification.configured(),
            "authenticator_configured": factors.configured()}

def valid_license_conditions(
    application_id: ResourceId,
    license_key: str
):
    key_hash = hash_license_key(license_key)

    return (
        License.license_key_hash == key_hash,
        License.application_id == application_id,
        License.status == "active",
        (
            License.expires_at.is_(None) |
            (
                License.expires_at >
                datetime.now(timezone.utc)
            )
        )
    )


def find_valid_license(
    application_id: ResourceId,
    license_key: str,
    db: Session
) -> License | None:

    return db.scalar(
        select(License).where(
            *valid_license_conditions(
                application_id,
                license_key
            )
        )
    )


@app.post(
    "/licenses/verify",
    response_model=LicenseVerifyResponse
)
def verify_license(
    http: Request,
    request: LicenseVerifyRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"

    license_record = find_valid_license(
        request.application_id,
        request.license_key,
        db
    )

    http.state.decision = "denied" if license_record is None else "allowed"
    if license_record is None:
        return LicenseVerifyResponse(
            valid=False,
            message="License is invalid"
        )

    return LicenseVerifyResponse(
        valid=True,
        message="License is valid"
    )


def device_label(agent: str) -> str:
    # Display a hint only. User-Agent is untrusted and never authorizes a request.
    browsers = [("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                ("Safari/", "Safari")]
    systems = [("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"),
               ("Windows", "Windows"), ("Macintosh", "macOS"), ("Linux", "Linux")]
    browser = next((name for fragment, name in browsers if fragment in agent), "Client")
    system = next((name for fragment, name in systems if fragment in agent), None)
    return f"{browser} on {system}" if system else browser


@app.get("/me/sessions")
def list_sessions(http: Request, response: Response, current_user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    rows = db.scalars(select(LoginSession).where(
        LoginSession.user_id == current_user.id, LoginSession.version == current_user.session_version,
        LoginSession.expires_at > datetime.now(timezone.utc)
    ).order_by(LoginSession.created_at.desc(), LoginSession.id))
    return [{"id": row.id, "device": row.device, "current": row.id == http.state.session_id,
             "created_at": row.created_at, "expires_at": row.expires_at} for row in rows]


@app.delete("/me/sessions/{session_id}", status_code=204)
def revoke_session(session_id: str, http: Request, current_user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    target = http.state.session_id if session_id == "current" else session_id
    db.execute(delete(LoginSession).where(
        LoginSession.user_id == current_user.id, LoginSession.id == target
    ))
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@app.post("/login", response_model=LoginResponse)
def login(
    http: Request,
    request: LoginRequest,
    response: Response,
    db: Session = Depends(get_db)
):

    wait = login_guard.begin(request.username)
    if wait:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
        )

    authenticated = None
    try:
        user = db.scalar(select(User).where(User.username == request.username))
        password_hash = user.password_hash if user is not None else _DUMMY_HASH
        password_ok = verify_password(request.password, password_hash)
        authenticated = user is not None and password_ok
        if authenticated and user.factor_secret:
            authenticated = False
            if not request.code:
                raise HTTPException(403, "Authenticator or backup code required.",
                                    headers={"Cache-Control": "no-store"})
            user = factors.lock_user(db, user)
            authenticated = factors.consume(user, request.code)
    finally:
        login_guard.finish(request.username, authenticated)

    if not authenticated:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
            headers={"Cache-Control": "no-store"},
        )
    http.state.actor_id = user.id
    access_token = create_access_token(user.id, user.session_version)
    claims = decode_access_token(access_token)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= datetime.now(timezone.utc)))
    db.add(LoginSession(
        id=claims["jti"], user_id=user.id, version=user.session_version,
        device=device_label(http.headers.get("user-agent", "")),
        created_at=datetime.fromtimestamp(claims["iat"], timezone.utc),
        expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc),
    ))
    db.commit()
    response.headers["Cache-Control"] = "no-store"

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@app.post("/register", status_code=201, response_model=RegisterResponse)
def register(request: RegisterRequest, db: Session = Depends(get_db)):

    if INVITE_CODE is not None and not secrets.compare_digest(
        (request.invite_code or "").encode(), INVITE_CODE.encode()
    ):
        raise HTTPException(status_code=403, detail="A valid beta invite code is required")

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

@app.post("/password/request", status_code=202)
def request_password_reset(request: recovery.RecoveryRequest, tasks: BackgroundTasks,
                           db: Session = Depends(get_db)):
    return recovery.request_code(request.email, db, tasks)


@app.post("/password/reset", status_code=204)
def reset_password(request: recovery.RecoveryConfirm, db: Session = Depends(get_db)):
    return recovery.reset(request, db)


@app.post("/me/email/request", status_code=204)
def request_verification(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return verification.request_code(current_user, db)


@app.post("/me/email/confirm", status_code=204)
def confirm_verification(request: verification.EmailCode, current_user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    return verification.confirm_code(current_user, db, request.code)


@app.post("/me/password", status_code=204)
def change_password(
    request: PasswordChange,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(request.current_password, current_user.password_hash):
        raise HTTPException(status_code=403, detail="Current password is incorrect.")
    if request.current_password == request.new_password:
        raise HTTPException(status_code=400, detail="Choose a different password.")

    # Only one concurrent change can succeed for this version of the account.
    result = db.execute(
        update(User)
        .where(User.id == current_user.id, User.session_version == current_user.session_version)
        .values(password_hash=hash_password(request.new_password),
                session_version=User.session_version + 1, reset_digest=None, reset_expires=None)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Sign in again.")
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@app.post("/me/2fa/setup")
def factor_setup(request: factors.PasswordProof, http: Request, response: Response,
                 user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return factors.begin(user, http.state.session_id, request)


@app.post("/me/2fa/enable")
def factor_enable(request: factors.Enrollment, http: Request, response: Response,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return factors.enable(db, user, http.state.session_id, request)


@app.post("/me/2fa/disable", status_code=204)
def factor_disable(request: factors.FactorProof, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    return factors.disable(db, user, request)


@app.post("/me/delete", status_code=204)
def delete_account(request: factors.DeleteAccount, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    return factors.remove_account(db, user, request)


@app.get("/me", response_model=ProfileResponse)
def get_profile(response: Response, current_user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "two_factor": current_user.factor_secret is not None,
        "email_verified": current_user.email_verified_at is not None,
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
    application_id: ResourceId,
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
    application_id: ResourceId,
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
    application_id: ResourceId,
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
    application_id: ResourceId,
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
    application_id: ResourceId,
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
    application_id: ResourceId,
    license_id: ResourceId,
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
    application_id: ResourceId,
    license_id: ResourceId,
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

def require_owned_application(
    application_id: ResourceId,
    current_user: User,
    db: Session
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


def require_entitlement(
    application_id: ResourceId,
    entitlement_id: ResourceId,
    db: Session
):
    entitlement = db.scalar(
        select(Entitlement).where(
            Entitlement.id == entitlement_id,
            Entitlement.application_id == application_id
        )
    )

    if entitlement is None:
        raise HTTPException(
            status_code=404,
            detail="Entitlement not found"
        )

    return entitlement


@app.post(
    "/applications/{application_id}/entitlements",
    response_model=EntitlementResponse,
    status_code=201
)
def create_entitlement(
    application_id: ResourceId,
    request: EntitlementCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    entitlement = Entitlement(
        application_id=application_id,
        code=request.code,
        name=request.name,
        description=request.description
    )

    db.add(entitlement)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Entitlement could not be created"
        )

    db.refresh(entitlement)

    return entitlement

@app.get(
    "/applications/{application_id}/entitlements",
    response_model=list[EntitlementResponse]
)
def get_entitlements(
    application_id: ResourceId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    return db.scalars(
        select(Entitlement)
        .where(
            Entitlement.application_id == application_id
        )
        .order_by(Entitlement.id)
    ).all()

@app.get(
    "/applications/{application_id}/entitlements/{entitlement_id}",
    response_model=EntitlementResponse
)
def get_entitlement(
    application_id: ResourceId,
    entitlement_id: ResourceId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    return require_entitlement(
        application_id, entitlement_id, db
    )

@app.patch(
    "/applications/{application_id}/entitlements/{entitlement_id}",
    response_model=EntitlementResponse
)
def update_entitlement(
    application_id: ResourceId,
    entitlement_id: ResourceId,
    request: EntitlementUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    entitlement = require_entitlement(
        application_id, entitlement_id, db
    )

    update_data = request.model_dump(
        exclude_unset=True
    )

    for field, value in update_data.items():
        setattr(entitlement, field, value)

    db.commit()
    db.refresh(entitlement)

    return entitlement


@app.delete(
    "/applications/{application_id}/entitlements/{entitlement_id}",
    status_code=204
)
def delete_entitlement(
    application_id: ResourceId,
    entitlement_id: ResourceId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    entitlement = require_entitlement(
        application_id, entitlement_id, db
    )

    db.delete(entitlement)
    db.commit()

    return Response(status_code=204)

def require_application_license(
    application_id: ResourceId,
    license_id: ResourceId,
    db: Session
):
    license_record = db.scalar(
        select(License).where(
            License.id == license_id,
            License.application_id == application_id
        )
    )

    if license_record is None:
        raise HTTPException(
            status_code=404,
            detail="License not found"
        )

    return license_record

@app.post(
    "/applications/{application_id}/licenses/{license_id}/entitlements",
    response_model=LicenseEntitlementResponse,
    status_code=201
)
def assign_license_entitlement(
    application_id: ResourceId,
    license_id: ResourceId,
    request: LicenseEntitlementCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    license_record = require_application_license(
        application_id, license_id, db
    )

    require_entitlement(
        application_id,
        request.entitlement_id,
        db
    )

    if license_record.status == "revoked":
        raise HTTPException(
            status_code=409,
            detail="Cannot assign entitlements to a revoked license"
        )

    assignment = LicenseEntitlement(
        license_id=license_id,
        entitlement_id=request.entitlement_id,
        application_id=application_id
    )

    db.add(assignment)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Entitlement assignment could not be created"
        )

    db.refresh(assignment)

    return assignment

@app.get(
    "/applications/{application_id}/licenses/{license_id}/entitlements",
    response_model=list[EntitlementResponse]
)
def get_license_entitlements(
    application_id: ResourceId,
    license_id: ResourceId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    require_application_license(
        application_id, license_id, db
    )

    entitlements = db.scalars(
        select(Entitlement)
        .join(
            LicenseEntitlement,
            (
                Entitlement.id ==
                LicenseEntitlement.entitlement_id
            ) & (
                Entitlement.application_id ==
                LicenseEntitlement.application_id
            )
        )
        .where(
            LicenseEntitlement.license_id == license_id,
            LicenseEntitlement.application_id == application_id
        )
        .order_by(Entitlement.id)
    ).all()

    return entitlements

@app.delete(
    "/applications/{application_id}/licenses/{license_id}/entitlements/{entitlement_id}",
    status_code=204
)
def remove_license_entitlement(
    application_id: ResourceId,
    license_id: ResourceId,
    entitlement_id: ResourceId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    require_owned_application(
        application_id, current_user, db
    )

    require_application_license(
        application_id, license_id, db
    )

    assignment = db.scalar(
        select(LicenseEntitlement).where(
            LicenseEntitlement.license_id == license_id,
            LicenseEntitlement.entitlement_id == entitlement_id,
            LicenseEntitlement.application_id == application_id
        )
    )

    if assignment is None:
        raise HTTPException(
            status_code=404,
            detail="Entitlement assignment not found"
        )

    db.delete(assignment)
    db.commit()

    return Response(status_code=204)


@app.post(
    "/entitlements/verify",
    response_model=EntitlementVerifyResponse
)
def verify_entitlement(
    http: Request,
    request: EntitlementVerifyRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"

    entitlement_id = db.scalar(
        select(Entitlement.id)
        .select_from(License)
        .join(
            LicenseEntitlement,
            (
                License.id ==
                LicenseEntitlement.license_id
            ) & (
                License.application_id ==
                LicenseEntitlement.application_id
            )
        )
        .join(
            Entitlement,
            (
                Entitlement.id ==
                LicenseEntitlement.entitlement_id
            ) & (
                Entitlement.application_id ==
                LicenseEntitlement.application_id
            )
        )
        .where(
            *valid_license_conditions(
                request.application_id,
                request.license_key
            ),
            Entitlement.code ==
            request.entitlement_code
        )
    )

    http.state.decision = "denied" if entitlement_id is None else "allowed"
    if entitlement_id is None:
        return EntitlementVerifyResponse(
            authorized=False,
            message="Access denied"
        )

    return EntitlementVerifyResponse(
        authorized=True,
        message="Access granted"
    )


@app.get("/dashboard", response_model=DashboardResponse)
def dashboard(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregate each child table separately to avoid multiplying counts."""
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(timezone.utc)
    owned = select(Application.id).where(Application.user_id == current_user.id)

    def grouped(model, *columns):
        return (
            select(model.application_id, *columns)
            .where(model.application_id.in_(owned))
            .group_by(model.application_id)
            .subquery()
        )

    licenses = grouped(
        License,
        func.count().label("total"),
        func.count().filter(
            License.status == "active",
            License.expires_at.is_(None) | (License.expires_at > now),
        ).label("active"),
    )
    features = grouped(Entitlement, func.count().label("total"))
    linked = grouped(
        LicenseEntitlement,
        func.count(LicenseEntitlement.entitlement_id.distinct()).label("total"),
    )
    query = (
        select(
            Application.id, Application.name, Application.description,
            func.coalesce(licenses.c.total, 0).label("licenses"),
            func.coalesce(licenses.c.active, 0).label("active"),
            func.coalesce(features.c.total, 0).label("entitlements"),
            func.coalesce(linked.c.total, 0).label("assigned"),
        )
        .outerjoin(licenses, licenses.c.application_id == Application.id)
        .outerjoin(features, features.c.application_id == Application.id)
        .outerjoin(linked, linked.c.application_id == Application.id)
        .where(Application.user_id == current_user.id)
        .order_by(Application.id.desc())
    )
    return {"username": current_user.username, "applications": db.execute(query).mappings().all()}
