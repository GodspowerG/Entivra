"""Run with python -m unittest discover -s tests after installing httpx and requirements."""
import os
import secrets
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

with patch.dict(os.environ, {
    "DB_PORT": "5432",
    "JWT_SECRET_KEY": secrets.token_urlsafe(48),
    "JWT_ALGORITHM": "HS256",
    "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "15",
}):
    from backend import main


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        overrides = patch.dict(main.app.dependency_overrides, {main.get_db: lambda: self.db})
        overrides.start()
        self.addCleanup(overrides.stop)
        self.client = self.enterContext(TestClient(main.app))

    def test_beta_registration(self):
        code = secrets.token_urlsafe(24)
        body = dict(username="tester", email="tester@example.com", password="example-password")
        with patch.object(main, "INVITE_CODE", code), TestClient(
            main.app, client=("192.0.2.77", 1234)
        ) as client:
            status = client.get("/status")
            self.assertTrue(status.json()["invite_required"])
            self.assertNotIn(code, status.text)
            for supplied in ({}, {"invite_code": "wrong"}, {"invite_code": "é"}):
                result = client.post("/register", json=body | supplied)
                self.assertEqual(result.status_code, 403)
                self.assertNotIn(code, result.text)
            self.db.scalar.assert_not_called()
            self.db.add.assert_not_called()
            self.db.scalar.return_value = None
            self.db.refresh.side_effect = lambda user: setattr(user, "id", 10)
            result = client.post("/register", json=body | {"invite_code": code})
            self.assertEqual(result.status_code, 201)
            self.assertNotIn(code, result.text)
            self.db.commit.assert_called_once()

    def test_login_and_profile(self):
        password = " test password "
        user = SimpleNamespace(id=1, session_version=0, factor_secret=None, email_verified_at=None, created_at=None, username="demo", email="demo@example.com",
                               password_hash=main.hash_password(password))
        self.db.scalar.return_value = self.db.get.return_value = user
        response = self.client.post("/login", json={"username": "demo", "password": password})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        token = response.json()["access_token"]
        profile = self.client.get("/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(profile.status_code, 200)
        self.assertNotIn("password_hash", profile.json())

    def test_failed_logins_use_same_response_and_verify_once(self):
        for user in (None, SimpleNamespace(password_hash="test-hash")):
            self.db.scalar.return_value = user
            with patch.object(main, "verify_password", return_value=False) as verify:
                response = self.client.post("/login", json={"username": "demo", "password": "wrong"})
                verify.assert_called_once_with("wrong", user.password_hash if user else main._DUMMY_HASH)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json(), {"detail": "Invalid username or password"})

    def test_invalid_inputs_are_omitted(self):
        value = "private" * 20
        for route, body in [
            ("/register", {"username": "demo", "password": value, "email": "demo@example.com"}),
            ("/login", {"username": "demo", "password": value}),
            ("/licenses/verify", {"application_id": 1, "license_key": value}),
            ("/entitlements/verify", {"application_id": 1, "license_key": value, "entitlement_code": "export"}),
        ]:
            with self.subTest(route=route):
                response = self.client.post(route, json=body)
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(value, response.text)
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertIn("loc", response.json()["detail"][0])
        self.db.scalar.assert_not_called()

    def test_missing_token(self):
        self.assertEqual(self.client.get("/me").status_code, 401)
        self.db.scalar.assert_not_called()

    def test_license_route_uses_shared_function(self):
        routes = [r for r in main.app.routes if getattr(r, "path", None) == "/licenses/verify"]
        self.assertEqual([r.endpoint for r in routes], [main.verify_license])

    def test_login_limit_runs_before_validation_and_database_access(self):
        with TestClient(main.app, client=("192.0.2.30", 1234)) as client:
            for _ in range(10):
                self.assertEqual(client.post("/login", json={}).status_code, 422)
            response = client.post("/login", json={"username": "demo", "password": "example"})
            self.assertEqual(response.status_code, 429)
            self.db.scalar.assert_not_called()

    def test_account_limit_across_clients_and_recovery(self):
        clock = Mock(return_value=0)
        body = {"username": "sample", "password": "example"}
        self.db.scalar.return_value = SimpleNamespace(id=1, session_version=0, factor_secret=None, password_hash="test")
        with (patch.object(main, "login_guard", main.LoginGuard(clock=clock)),
              patch.object(main, "verify_password", return_value=False) as verify,
              TestClient(main.app, client=("192.0.2.40", 1234)) as first,
              TestClient(main.app, client=("192.0.2.41", 1234)) as second):
            for _ in range(5):
                self.assertEqual(first.post("/login", json=body).status_code, 401)
            clock.return_value = 15
            response = second.post("/login", json=body)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.headers["Retry-After"], "45")
            self.assertEqual(verify.call_count, 5)
            self.assertEqual(self.db.scalar.call_count, 5)
            verify.return_value = True
            self.assertEqual(second.post("/login", json=dict(body, username="other")).status_code, 200)
            clock.return_value = 60
            self.assertEqual(second.post("/login", json=body).status_code, 200)

    def test_unknown_username_has_same_limit(self):
        self.db.scalar.return_value = None
        with (patch.object(main, "login_guard", main.LoginGuard()),
              patch.object(main, "verify_password", return_value=False),
              TestClient(main.app, client=("192.0.2.42", 1234)) as client):
            for expected in [401] * 5 + [429]:
                result = client.post("/login", json={"username": "unknown", "password": "example"})
                self.assertEqual(result.status_code, expected)

    def test_success_resets_failures_and_errors_release_slots(self):
        guard = main.LoginGuard(clock=lambda: 0)
        for _ in range(4):
            self.assertEqual(guard.begin("demo"), 0)
            guard.finish("demo", False)
        self.assertEqual(guard.begin("demo"), 0)
        self.assertEqual(guard.begin("demo"), 60)
        guard.finish("demo", None)
        self.assertEqual(guard.begin("demo"), 0)
        guard.finish("demo", True)
        for _ in range(5):
            self.assertEqual(guard.begin("demo"), 0)
        self.assertEqual(guard.begin("demo"), 1)

    def test_openapi_account_responses(self):
        schema = main.app.openapi()
        for route, method, status, fields in [
            ("/login", "post", "200", {"access_token", "token_type"}),
            ("/register", "post", "201", {"user_id", "username", "email", "message"}),
            ("/me", "get", "200", {"user_id", "username", "email", "created_at", "email_verified", "two_factor"}),
        ]:
            response = schema["paths"][route][method]["responses"][status]
            ref = response["content"]["application/json"]["schema"]["$ref"]
            model = schema["components"]["schemas"][ref.split("/")[-1]]
            self.assertEqual(set(model["properties"]), fields)

    def test_protected_api_contract(self):
        public = {"/password/request", "/password/reset", "/", "/status", "/login", "/register", "/licenses/verify", "/entitlements/verify"}
        for path, methods in main.app.openapi()["paths"].items():
            for method, operation in methods.items():
                with self.subTest(path=path, method=method):
                    if path in public:
                        self.assertFalse(operation.get("security"))
                        continue
                    self.assertEqual(operation["security"], [{"HTTPBearer": []}])
                    url = path.format(session_id="current", application_id=1, license_id=1, entitlement_id=1)
                    self.assertEqual(self.client.request(method, url).status_code, 401)
        self.db.scalar.assert_not_called()

    def test_landing_page_and_api_content_negotiation(self):
        response = self.client.get("/", headers={"Accept": "text/html"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["vary"], "Accept")
        self.assertIn("Every identity.", response.text)
        self.assertEqual(self.client.get("/").json(), {"message": "Welcome to Entivra"})
        for asset in ("style.css", "app.js", "identity.webp"):
            self.assertEqual(self.client.get("/ui/" + asset).status_code, 200)
