"""Exercise the Phase 12 upgrade with existing disposable data."""
import os
import secrets
from alembic.config import Config
from alembic import command
from sqlalchemy import text
from fastapi.testclient import TestClient
from backend.database import engine
from backend.main import app
from backend.security import hash_password, hash_license_key


def check():
    if (os.environ.get("ENTIVRA_DISPOSABLE_RUN") != "1" or engine.url.host != "127.0.0.1"
            or engine.url.render_as_string(hide_password=False) != os.environ["ENTIVRA_TEST_POSTGRES_URL"]):
        raise RuntimeError("Run through scripts/test_postgres.py")
    config = Config("alembic.ini")
    command.upgrade(config, "e82070b59662")
    password = secrets.token_urlsafe(24)
    key = "ENT-" + secrets.token_urlsafe(32)
    with engine.begin() as db:
        uid = db.scalar(text("INSERT INTO users(username,email,password_hash) VALUES "
                             "('legacy','legacy@example.com',:password) RETURNING id"),
                        {"password":hash_password(password)})
        aid = db.scalar(text("INSERT INTO applications(user_id,name) VALUES (:uid,'Legacy') RETURNING id"),
                        {"uid":uid})
        lid = db.scalar(text("INSERT INTO licenses(application_id,license_key_hash) VALUES "
                             "(:aid,:digest) RETURNING id"), {"aid":aid,"digest":hash_license_key(key)})
        fid = db.scalar(text("INSERT INTO entitlements(application_id,name,code) VALUES "
                             "(:aid,'Export','export') RETURNING id"), {"aid":aid})
        db.execute(text("INSERT INTO license_entitlements(application_id,license_id,entitlement_id) "
                        "VALUES (:aid,:lid,:fid)"), {"aid":aid,"lid":lid,"fid":fid})
    command.upgrade(config, "head")
    with TestClient(app) as client:
        login = client.post("/login",json={"username":"legacy","password":password})
        assert login.status_code == 200
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        profile = client.get("/me").json()
        assert profile["user_id"] == uid and not profile["two_factor"] and not profile["email_verified"]
        assert client.get("/dashboard").json()["applications"][0]["assigned"] == 1
        assert client.post("/entitlements/verify",json={"application_id":aid, "license_key":key,
                                                       "entitlement_code":"export"}).json()["authorized"]
    print("Existing account, app, license and entitlement survived the upgrade")


if __name__ == "__main__":
    check()
