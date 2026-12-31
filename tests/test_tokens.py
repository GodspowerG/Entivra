import os
import secrets
import unittest
from time import time
from unittest.mock import Mock, patch

import jwt
from fastapi.testclient import TestClient

with patch.dict(os.environ, {
    "DB_PORT": "5432",
    "JWT_SECRET_KEY": secrets.token_urlsafe(48),
    "JWT_ALGORITHM": "HS256",
    "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "15",
}):
    from backend import main, security


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.claims = security.decode_access_token(security.create_access_token(12))

    def sign(self, claims):
        return jwt.encode(claims, security.JWT_SECRET_KEY, algorithm="HS256")

    def test_access_token_contract(self):
        self.assertEqual(self.claims["sub"], "12")
        self.assertEqual(self.claims["exp"] - self.claims["iat"], security.TOKEN_SECONDS)
        other = security.decode_access_token(security.create_access_token(12))
        self.assertNotEqual(self.claims["jti"], other["jti"])

    def test_required_fields(self):
        for field in ("session_version", "sub", "iss", "aud", "iat", "exp", "jti", "token_use"):
            claims = self.claims.copy()
            del claims[field]
            with self.subTest(field=field), self.assertRaises(jwt.InvalidTokenError):
                security.decode_access_token(self.sign(claims))

    def test_invalid_claims(self):
        now = int(time())
        for changes in [
            {"session_version": True}, {"session_version": -1},
            {"iss": "other"}, {"aud": "other"}, {"token_use": "refresh"},
            {"sub": "0"}, {"sub": "2147483648"}, {"jti": ""},
            {"iat": now - 120, "exp": now - 60}, {"iat": now + 60},
            {"exp": self.claims["exp"] + 1}, {"iat": []},
        ]:
            with self.subTest(changes=changes), self.assertRaises(jwt.InvalidTokenError):
                security.decode_access_token(self.sign(self.claims | changes))

    def test_invalid_token_rejected_before_user_lookup(self):
        db = Mock()
        old = self.sign({"sub": "12", "exp": self.claims["exp"]})
        foreign = jwt.encode(self.claims, secrets.token_urlsafe(48), algorithm="HS256")
        with (patch.dict(main.app.dependency_overrides, {main.get_db: lambda: db}),
              TestClient(main.app) as client):
            for token in (old, foreign, "invalid"):
                response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["www-authenticate"], "Bearer")
                self.assertEqual(response.json(), {"detail": "Invalid or missing access token"})
        db.scalar.assert_not_called()

    def test_configuration(self):
        env = dict(JWT_SECRET_KEY=secrets.token_urlsafe(32), JWT_ALGORITHM="HS256",
                   JWT_ACCESS_TOKEN_EXPIRE_MINUTES="15")
        with patch.dict(os.environ, env):
            self.assertEqual(security._token_config()[2], 900)
            for invalid in [
                {"JWT_SECRET_KEY": "short"}, {"JWT_ALGORITHM": "unsupported"},
                {"JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "0"},
                {"JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "61"},
            ]:
                with patch.dict(os.environ, invalid), self.assertRaises(ValueError):
                    security._token_config()
