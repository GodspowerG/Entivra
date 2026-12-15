from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
import jwt

from backend.database import get_db
from backend.models import User
from backend.schemas import RegisterRequest
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from backend.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token
)

class LicenseRequest(BaseModel):
    license_key: str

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

@app.post("/licenses/verify")
def verify_license(request: LicenseRequest):
    if request.license_key == "ENTIVRA-1234":
        return {"valid": True, "message": "Access granted"}
    else:
        raise HTTPException(
            status_code=403,
            detail="Invalid license key"
        )

@app.post("/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):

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