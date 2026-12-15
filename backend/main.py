from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.database import get_db
from backend.models import User
from backend.schemas import RegisterRequest
from backend.security import hash_password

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
def login(request: LoginRequest):
    if request.password == "entivra123" and request.username == "admin":
        return {"valid": True, "message": "Login Successful"}
    else:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )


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