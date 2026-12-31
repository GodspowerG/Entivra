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
        self.client = self.enterContext(TestClient(main.app, client=("test-" + self.id(), 1234)))

    def account(self, name):
        data = {"username": name, "password": "private-password-1"}
        response = self.client.post("/register", json=dict(data, email=name+"@example.com"))
        self.assertEqual(response.status_code, 201)
        login = self.client.post("/login", json=data)
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]
        self.client.headers["Authorization"] = "Bearer " + token
        return token

    def begin_factor(self, username):
        import pyotp
        self.enterContext(patch.dict(os.environ, {"ENTIVRA_FACTOR_KEY":secrets.token_urlsafe(48)}))
        self.account(username)
        proof = {"password":"private-password-1"}
        setup = self.client.post("/me/2fa/setup", json=proof)
        self.assertEqual(setup.status_code, 200)
        self.assertEqual(setup.headers["cache-control"], "no-store")
        data = setup.json()
        return data["setup"], pyotp.TOTP(data["secret"])

    def enroll(self, username):
        from time import time
        setup, app = self.begin_factor(username)
        response = self.client.post("/me/2fa/enable",json={"setup":setup, "code":app.at(time()-30)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        codes = response.json()["backup_codes"]
        self.assertEqual(len(set(codes)), 8)
        self.assertEqual(self.client.get("/me").status_code, 401)
        return app, codes

    def test_factor_lifecycle(self):
        c = self.client
        app, codes = self.enroll("factoruser")
        auth = dict(username="factoruser", password="private-password-1")
        missing = c.post("/login", json=auth)
        self.assertEqual(missing.status_code, 403)
        self.assertNotIn("access_token", missing.text)
        code = app.now()
        result = c.post("/login", json=dict(auth, code=code))
        self.assertEqual(result.status_code, 200)
        c.headers["Authorization"] = "Bearer " + result.json()["access_token"]
        self.assertTrue(c.get("/me").json()["two_factor"])
        self.assertEqual(c.post("/login", json=dict(auth, code=code)).status_code, 401)
        self.assertEqual(c.post("/login", json=dict(auth, code=codes[0])).status_code, 200)
        self.assertEqual(c.post("/login", json=dict(auth, code=codes[0])).status_code, 401)
        self.assertEqual(c.post("/me/2fa/disable", json=dict(password="wrong",code=codes[1])).status_code,403)
        self.assertEqual(c.post("/me/2fa/disable", json=dict(password=auth["password"],code=codes[1])).status_code,204)
        self.assertEqual(c.get("/me").status_code,401)
        self.assertEqual(c.post("/login",json=auth).status_code,200)

    def test_enrollment_bound_to_session(self):
        setup, app = self.begin_factor("binding")
        c = self.client
        auth = dict(username="binding",password="private-password-1")
        second = c.post("/login",json=auth).json()["access_token"]
        proof = {"setup":setup,"code":app.now()}
        self.assertEqual(c.post("/me/2fa/enable",headers={"Authorization":"Bearer "+second},json=proof).status_code,400)
        self.assertEqual(c.post("/me/2fa/enable",json=dict(proof,setup="invalid")).status_code,400)
        self.assertFalse(c.get("/me").json()["two_factor"])
        with patch.dict(os.environ, {"ENTIVRA_FACTOR_KEY":""}):
            self.assertEqual(c.post("/me/2fa/setup",json={"password":auth["password"]}).status_code,503)

    def test_delete_only_owned_data(self):
        c = self.client
        other = self.account("separate")
        other_app = c.post("/applications",json={"name":"Unrelated"}).json()["id"]
        _, codes = self.enroll("removeme")
        auth = dict(username="removeme", password="private-password-1", code=codes[0])
        c.headers["Authorization"] = "Bearer " + c.post("/login", json=auth).json()["access_token"]
        aid = c.post("/applications",json={"name":"Delete test"}).json()["id"]
        path = f"/applications/{aid}"
        fid = c.post(path+"/entitlements",json={"code":"export","name":"Export"}).json()["id"]
        lic = c.post(path+"/licenses",json={}).json()
        link = path + "/licenses/" + str(lic["id"]) + "/entitlements"
        self.assertEqual(c.post(link,json={"entitlement_id":fid}).status_code,201)
        proof = dict(password=auth["password"], confirmation="DELETE removeme",code=codes[1])
        for changed, expected in [({"confirmation":"DELETE separate"},400),
                                  ({"password":"wrong"},403), ({"code":None},403)]:
            self.assertEqual(c.post("/me/delete",json=proof | changed).status_code,expected)
        self.assertEqual(c.get(path).status_code,200)
        self.assertEqual(c.post("/me/delete",json=proof).status_code,204)
        self.assertEqual(c.get("/me").status_code,401)
        self.assertEqual(c.post("/login",json=dict(auth,code=codes[2])).status_code,401)
        check = c.post("/licenses/verify",json={"application_id":aid,"license_key":lic["license_key"]})
        self.assertFalse(check.json()["valid"])
        c.headers["Authorization"] = "Bearer "+other
        self.assertEqual(c.get(f"/applications/{other_app}").status_code,200)

    def test_mail_transport(self):
        from io import BytesIO
        with (patch.dict(os.environ, {"RESEND_API_KEY":"dummy", "ENTIVRA_EMAIL_FROM":"test@example.com"}),
              patch.object(main.verification, "urlopen", return_value=BytesIO(b'{"id":"ok"}')) as sent):
            main.verification.send_code("qa@example.com", "ABCD12345678")
            message = json.loads(sent.call_args.args[0].data)
            self.assertEqual(message["to"], ["qa@example.com"])
            self.assertIn("ABCD12345678", message["text"])
            sent.return_value = BytesIO(b'{"id":"ok"}')
            main.recovery.deliver("qa@example.com", "1"*20)
            self.assertIn("1"*20, json.loads(sent.call_args.args[0].data)["text"])

    def recovery_setup(self):
        self.enterContext(patch.dict(os.environ, {"RESEND_API_KEY":"test", "ENTIVRA_EMAIL_FROM":"test@example.com"}))
        self.account("resetuser")
        with patch.object(main.verification, "send_code") as mail:
            self.client.post("/me/email/request")
            address, code = mail.call_args.args
            self.assertEqual(self.client.post("/me/email/confirm", json={"code":code}).status_code, 204)
        return address, self.enterContext(patch.object(main.recovery, "deliver"))

    def test_recovery_privacy_and_replay(self):
        email, deliver = self.recovery_setup()
        c = self.client
        original = c.headers.pop("Authorization")
        for address in ("missing@example.com", email, email):
            response = c.post("/password/request", json={"email":address})
            self.assertEqual((response.status_code, response.content), (202, b""))
        deliver.assert_called_once()
        self.assertEqual(deliver.call_args.args[0], email)
        new = secrets.token_urlsafe(18)
        body = dict(email=email, code=deliver.call_args.args[1], new_password=new)
        for edits, expected in [({"email":"other@example.com"},400), ({"new_password":"tiny"},422),
                                ({},204), ({},400)]:
            response = c.post("/password/reset", json=body | edits)
            self.assertEqual(response.status_code, expected)
            self.assertNotIn(body["code"], response.text)
            self.assertNotIn(new, response.text)
        self.assertEqual(c.get("/me", headers={"Authorization":original}).status_code, 401)
        for password, expected in [("private-password-1",401), (new,200)]:
            self.assertEqual(c.post("/login",json=dict(username="resetuser",password=password)).status_code, expected)

    def test_recovery_expiry_and_change(self):
        from datetime import datetime, timedelta, timezone
        email, deliver = self.recovery_setup()
        c = self.client
        with patch.object(main.recovery, "datetime") as clock:
            clock.now.return_value = datetime.now(timezone.utc) - timedelta(minutes=16)
            c.post("/password/request", json={"email":email})
        def confirm():
            return c.post("/password/reset", json=dict(email=email, code=deliver.call_args.args[1],
                                                        new_password="replacement-password")).status_code
        self.assertEqual(confirm(),400)
        c.post("/password/request",json={"email":email})
        self.assertEqual(deliver.call_count,2)
        self.assertEqual(c.post("/me/password",json=dict(current_password="private-password-1",
                                                          new_password="changed-password")).status_code,204)
        self.assertEqual(confirm(),400)

    def test_unverified_recovery_and_no_mail(self):
        self.account("pending")
        body = dict(email="pending@example.com")
        with patch.dict(os.environ, {"RESEND_API_KEY":""}):
            self.assertEqual(self.client.post("/password/request",json=body).status_code,503)
        with patch.dict(os.environ, {"RESEND_API_KEY":"test", "ENTIVRA_EMAIL_FROM":"test@example.com"}), patch.object(main.recovery,"deliver") as mail:
            self.assertEqual(self.client.post("/password/request",json=body).status_code,202)
            mail.assert_not_called()

    def test_session_revocation_and_isolation(self):
        c = self.client
        first = self.account("sessions")
        path = "/me/sessions"
        first_id = c.get(path).json()[0]["id"]
        other = self.account("unrelated")
        self.assertEqual(len(c.get(path).json()), 1)
        self.assertEqual(c.delete(path + "/" + first_id).status_code, 204)
        auth = {"username":"sessions", "password":"private-password-1"}
        second = c.post("/login", json=auth).json()["access_token"]
        c.headers["Authorization"] = "Bearer " + second
        response = c.get(path)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn(first, response.text)
        self.assertNotIn(second, response.text)
        rows = response.json()
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["id"] for r in rows if not r["current"]], [first_id])
        self.assertEqual(c.delete(path + "/" + first_id).status_code, 204)
        self.assertEqual(c.get("/me", headers={"Authorization":"Bearer "+first}).status_code, 401)
        self.assertEqual(len(c.get(path).json()), 1)
        self.assertEqual(c.delete(path + "/current").status_code, 204)
        self.assertEqual(c.get("/dashboard").status_code, 401)
        self.assertEqual(c.get("/me", headers={"Authorization":"Bearer "+other}).status_code, 200)

    @patch.dict(os.environ, {"RESEND_API_KEY":"test", "ENTIVRA_EMAIL_FROM":"test@example.com"})
    def test_email_verification(self):
        c = self.client
        self.account("verifyme")
        self.assertFalse(c.get("/me").json()["email_verified"])
        with patch.object(main.verification, "send_code") as send:
            response = c.post("/me/email/request")
            self.assertEqual(response.status_code, 204)
            address, code = send.call_args.args
            self.assertEqual(address, "verifyme@example.com")
            self.assertNotIn(code, response.text)
            self.assertEqual(c.post("/me/email/request").status_code, 429)
            send.assert_called_once()
        def confirm(value):
            return c.post("/me/email/confirm", json={"code": value}).status_code
        self.assertEqual(confirm("invalid"), 422)
        self.assertEqual(confirm(("A" if code[0] != "A" else "B") + code[1:]), 400)
        self.assertEqual(confirm(code.lower()), 204)
        self.assertEqual(confirm(code), 400)
        self.assertTrue(c.get("/me").json()["email_verified"])
        self.assertEqual(c.post("/me/email/request").status_code, 409)

    @patch.dict(os.environ, {"RESEND_API_KEY":"test", "ENTIVRA_EMAIL_FROM":"test@example.com"})
    def test_expired_email_code(self):
        from datetime import datetime, timedelta, timezone
        self.account("expiredmail")
        with patch.object(main.verification, "send_code") as send:
            with patch.object(main.verification, "datetime") as clock:
                clock.now.return_value = datetime.now(timezone.utc) - timedelta(minutes=16)
                self.assertEqual(self.client.post("/me/email/request").status_code, 204)
            code = send.call_args.args[1]
            self.assertEqual(self.client.post("/me/email/confirm", json={"code":code}).status_code, 400)
            self.assertFalse(self.client.get("/me").json()["email_verified"])
            self.assertEqual(self.client.post("/me/email/request").status_code, 204)

    def test_email_delivery_disabled(self):
        self.account("nomail")
        with patch.dict(os.environ, {"RESEND_API_KEY": ""}):
            self.assertEqual(self.client.post("/me/email/request").status_code, 503)
        self.assertFalse(self.client.get("/me").json()["email_verified"])

    def test_password_change_invalidates_all_sessions(self):
        c = self.client
        first = self.account("passwordtest")
        auth = dict(username="passwordtest", password="private-password-1")
        second = c.post("/login", json=auth).json()["access_token"]
        path = "/me/password"
        change = dict(current_password=auth["password"], new_password=secrets.token_urlsafe(24))
        for overrides, status in [
            ({"current_password": "wrong"}, 403),
            ({"new_password": "x7Z9!"}, 422),
            ({"new_password": auth["password"]}, 400),
            ({"new_password": " " * 12}, 422),
        ]:
            response = c.post(path, json=change | overrides)
            self.assertEqual(response.status_code, status)
            for value in (change | overrides).values():
                self.assertNotIn(value, response.text)
        self.assertEqual(c.get("/me").status_code, 200)
        self.assertEqual(c.post(path, json=change).status_code, 204)
        for token in (first, second):
            self.assertEqual(c.get("/dashboard", headers={"Authorization": "Bearer "+token}).status_code, 401)
        self.assertEqual(c.post("/login", json=auth).status_code, 401)
        auth["password"] = change["new_password"]
        fresh = c.post("/login", json=auth).json()["access_token"]
        self.assertEqual(c.get("/me", headers={"Authorization": "Bearer "+fresh}).status_code, 200)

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
