"""Database integration and audit checks. All test data is temporary."""
import json
import os
import secrets
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

with patch.dict(os.environ, {
    "DB_PORT": "5432",
    "JWT_SECRET_KEY": secrets.token_urlsafe(48),
    "JWT_ALGORITHM": "HS256",
    "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "15",
}):
    from backend import main, schemas
    from backend.database import Base


class ValidationTests(unittest.TestCase):
    def test_registration(self):
        data = dict(username="demo", email="demo@example.com", password=" pass phrase ")
        self.assertEqual(schemas.RegisterRequest(**data).password, data["password"])
        for change in ({"username": "   "}, {"username": " demo"},
                       {"password": " " * 8}, {"username": "demo\x00"}):
            with self.assertRaises(ValidationError):
                schemas.RegisterRequest(**(data | change))

    def test_updates(self):
        for model in (schemas.ApplicationUpdate, schemas.EntitlementUpdate):
            for data in ({}, {"name": None}, {"name": "  "}, {"description": "x"*2001}):
                with self.assertRaises(ValidationError):
                    model(**data)
            self.assertIsNone(model(description=None).description)
            self.assertEqual(model(name=" Demo ").name, "Demo")

    def test_strict_body_ids(self):
        for value in (True, "1", 0, -1, 2147483648, 1.5):
            with self.assertRaises(ValidationError):
                schemas.LicenseVerifyRequest(application_id=value, license_key="sample")


class SecurityFlow(unittest.TestCase):
    def setUp(self):
        url = os.getenv("ENTIVRA_TEST_POSTGRES_URL")
        if url:
            self.assertTrue(url.startswith("postgresql+psycopg://"))
            engine = create_engine(url)
        else:
            engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
            @event.listens_for(engine, "connect")
            def enable_fk(connection, record):
                connection.execute("PRAGMA foreign_keys=ON")
        self.addCleanup(engine.dispose)
        conn = self.enterContext(engine.connect())
        transaction = conn.begin()
        self.addCleanup(transaction.rollback)
        if url:
            schema = "test_" + secrets.token_hex(12)
            conn.execute(CreateSchema(schema))
            conn.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(conn)

        def test_db():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        self.enterContext(patch.dict(main.app.dependency_overrides, {main.get_db: test_db}))
        self.client = self.enterContext(TestClient(main.app, client=("192.0.2.80", 1234)))

    def account(self, name):
        data = {"username": name, "password": "private-password-1"}
        response = self.client.post("/register", json=dict(data, email=name+"@example.com"))
        self.assertEqual(response.status_code, 201)
        login = self.client.post("/login", json=data)
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]
        self.client.headers["Authorization"] = "Bearer " + token
        return token

    def test_license_lifecycle_and_ownership(self):
        c = self.client
        with self.assertLogs("entivra.audit", level="INFO") as logs:
            token = self.account("owner")
            app_id = c.post("/applications", json={"name": "App"}).json()["id"]
            path = f"/applications/{app_id}"
            for invalid in ("0", "-1", "2147483648"):
                self.assertEqual(c.get("/applications/"+invalid).status_code, 422)
            self.assertEqual(c.patch(path, json={}).status_code, 422)
            license_data = c.post(path+"/licenses", json={}).json()
            license_path = path + "/licenses/" + str(license_data["id"])
            key = {"application_id": app_id, "license_key": license_data["license_key"]}
            self.assertTrue(c.post("/licenses/verify", json=key).json()["valid"])
            self.assertNotIn("license_key", c.get(license_path).json())
            feature = {"code": "export", "name": "Export"}
            fid = c.post(path+"/entitlements", json=feature).json()["id"]
            self.assertEqual(c.post(path+"/entitlements", json=feature).status_code, 409)

            def authorized():
                return c.post("/entitlements/verify", json=dict(key, entitlement_code="export")).json()["authorized"]

            self.assertFalse(authorized())
            assignment = {"entitlement_id": fid}
            self.assertEqual(c.post(license_path+"/entitlements", json=assignment).status_code, 201)
            self.assertTrue(authorized())
            self.account("second")
            self.assertEqual(c.get(path).status_code, 404)
            self.assertEqual(c.get(license_path).status_code, 404)
            self.assertEqual(c.patch(license_path+"/status", json={"status": "revoked"}).status_code, 404)
            c.headers["Authorization"] = "Bearer " + token
            for status in ("suspended", "active", "revoked"):
                result = c.patch(license_path+"/status", json={"status": status})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(authorized(), status == "active")
            self.assertEqual(c.patch(license_path+"/status", json={"status": "active"}).status_code, 409)
        events = [json.loads(r.getMessage()) for r in logs.records]
        self.assertTrue({"allowed", "denied", "rejected", "success"} <= {e["result"] for e in events})
        self.assertTrue(any(e["actor_id"] for e in events))
        self.assertTrue(any(e["resources"].get("license_id") == license_data["id"] for e in events))
        for secret in (token, key["license_key"], "private-password-1", "owner@example.com"):
            self.assertNotIn(secret, str(logs.output))

    def test_sanitized_errors_and_request_id(self):
        db = Mock()
        db.scalar.side_effect = OperationalError("private-query", {}, Exception("private-data"))
        with (patch.dict(main.app.dependency_overrides, {main.get_db: lambda: db}),
              self.assertLogs("entivra.audit", level="INFO") as logs):
            invalid = self.client.post("/licenses/verify", json={"private-field": "private-key"})
            self.assertEqual(invalid.status_code, 422)
            response = self.client.post("/licenses/verify?key=private-url",
                                        json={"application_id": 1, "license_key": "private-key"})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertIn(response.headers["x-request-id"], str(logs.output))
            self.assertNotIn("private-", str(logs.output)+invalid.text+response.text)

    def test_throttled_requests_logged(self):
        with (TestClient(main.app, client=("192.0.2.81", 1234)) as client,
              self.assertLogs("entivra.audit", level="INFO") as logs):
            for _ in range(6):
                response = client.post("/register", json={})
        self.assertEqual(response.status_code, 429)
        event = json.loads(logs.records[-1].getMessage())
        self.assertEqual((event["route"], event["status"]), ("/register", 429))

    def test_dashboard_counts_and_owner_isolation(self):
        from datetime import datetime, timezone, timedelta
        from backend.models import License
        c = self.client
        self.account("dashboard")
        self.assertEqual(c.get("/dashboard").json()["applications"], [])
        aid = c.post("/applications", json={"name": "First"}).json()["id"]
        path = f"/applications/{aid}"
        ids = [c.post(path+"/licenses", json={}).json()["id"] for _ in range(5)]
        for lid, status in zip(ids, ["suspended", "revoked"]):
            self.assertEqual(c.patch(f"{path}/licenses/{lid}/status", json={"status":status}).status_code, 200)
        from contextlib import contextmanager
        with contextmanager(main.app.dependency_overrides[main.get_db])() as db:
            db.get(License, ids[2]).expires_at = datetime.now(timezone.utc) - timedelta(days=1)
            db.commit()
        for code in ("export", "upload"):
            fid = c.post(path+"/entitlements", json={"code":code, "name":code}).json()["id"]
        for lid in ids[3:]:
            self.assertEqual(c.post(f"{path}/licenses/{lid}/entitlements", json={"entitlement_id":fid}).status_code, 201)
        c.post("/applications", json={"name":"Empty"})
        result = c.get("/dashboard")
        self.assertEqual(result.headers["cache-control"], "no-store")
        empty, first = result.json()["applications"]
        self.assertEqual(empty["active"], 0)
        self.assertEqual(first, dict(name="First", id=aid, description=None, licenses=5,
                                     active=2, entitlements=2, assigned=1))
        self.assertEqual(c.delete(path).status_code, 409)
        empty_path = f"/applications/{empty['id']}"
        self.assertEqual(c.patch(empty_path, json={"description": "First draft"}).status_code, 200)
        self.assertIsNone(c.patch(empty_path, json={"description": None}).json()["description"])
        self.account("newowner")
        self.assertEqual(c.patch(empty_path, json={"name": "Renamed"}).status_code, 404)
        self.assertEqual(c.delete(empty_path).status_code, 404)
        self.assertEqual(c.get("/dashboard").json()["applications"], [])
