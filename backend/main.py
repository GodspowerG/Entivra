from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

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