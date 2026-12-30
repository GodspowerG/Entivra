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

    def test_login_and_profile(self):
        password = " test password "
        user = SimpleNamespace(id=1, created_at=None, username="demo", email="demo@example.com",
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
        self.db.get.assert_not_called()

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
