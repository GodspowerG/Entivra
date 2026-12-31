"""PostgreSQL-only checks called by the disposable cluster runner."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from fastapi.testclient import TestClient

from backend.database import SessionLocal, engine
from backend.main import app
from backend.models import License
from backend.security import hash_license_key


class MigratedAPI(unittest.TestCase):
    def setUp(self):
        self.c = self.enterContext(TestClient(app, client=("192.0.2.90", 1234)))
        self.c.headers.update(self.auth)

    @classmethod
    def setUpClass(cls):
        if not os.getenv("ENTIVRA_DISPOSABLE_RUN") or engine.url.host != "127.0.0.1" or (
            engine.url.render_as_string(hide_password=False) != os.environ["ENTIVRA_TEST_POSTGRES_URL"]
        ):
            raise RuntimeError("Use scripts/test_postgres.py")
        with TestClient(app) as c:
            credentials = dict(username="phase9", password="example-password")
            response = c.post("/register", json=dict(credentials, email="phase9@example.com"))
            if response.status_code != 201:
                raise RuntimeError("Expected a new test database")
            token = c.post("/login", json=credentials).json()["access_token"]
            cls.auth = {"Authorization": "Bearer " + token}

    def application(self, name="Demo"):
        result = self.c.post("/applications", json={"name": name})
        self.assertEqual(result.status_code, 201)
        return "/applications/" + str(result.json()["id"])

    def resources(self):
        path = self.application()
        license_data = self.c.post(path+"/licenses", json={}).json()
        feature = self.c.post(path+"/entitlements", json={"code": "export", "name": "Export"}).json()
        return path, path+"/licenses/"+str(license_data["id"]), feature["id"]

    def test_profile_and_application_crud(self):
        self.assertEqual(self.c.get("/status").json()["status"], "Online")
        self.assertEqual(self.c.get("/me").json()["username"], "phase9")
        path = self.application("Temporary")
        item = self.c.patch(path, json={"name": "  Changed ", "description": "Test"}).json()
        self.assertEqual(item["name"], "Changed")
        self.assertIn(item, self.c.get("/applications").json())
        self.assertIsNone(self.c.patch(path, json={"description": None}).json()["description"])
        self.assertEqual(self.c.delete(path).status_code, 204)
        self.assertEqual(self.c.get(path).status_code, 404)

    def test_expiration_and_key_storage(self):
        path = self.application()
        now = datetime.now(timezone.utc)
        for invalid in [now - timedelta(hours=1), now.replace(tzinfo=None)]:
            self.assertEqual(self.c.post(path+"/licenses", json={"expires_at": invalid.isoformat()}).status_code, 422)
        future = (now + timedelta(days=1)).isoformat()
        result = self.c.post(path+"/licenses", json={"expires_at": future})
        self.assertEqual(result.headers["cache-control"], "no-store")
        data = result.json()
        key = {k: data[k] for k in ("application_id", "license_key")}
        self.assertTrue(self.c.post("/licenses/verify", json=key).json()["valid"])
        self.assertNotIn(key["license_key"], self.c.get(path+"/licenses").text)
        with SessionLocal.begin() as db:
            row = db.get(License, data["id"])
            self.assertEqual(row.license_key_hash, hash_license_key(key["license_key"]))
            row.expires_at = now - timedelta(minutes=1)
        self.assertFalse(self.c.post("/licenses/verify", json=key).json()["valid"])

    def test_feature_assignment_and_removal(self):
        path, license_path, fid = self.resources()
        c = self.c
        feature = path + "/entitlements/" + str(fid)
        renamed = c.patch(feature, json={"name": "Export PDF"}).json()
        self.assertEqual(renamed["name"], "Export PDF")
        self.assertEqual(c.get(feature).json(), renamed)
        self.assertIn(renamed, c.get(path+"/entitlements").json())
        assigned = license_path + "/entitlements"
        self.assertEqual(c.post(assigned, json={"entitlement_id": fid}).status_code, 201)
        self.assertEqual(c.get(assigned).json(), [renamed])
        self.assertEqual(c.delete(assigned+"/"+str(fid)).status_code, 204)
        self.assertEqual(c.delete(assigned+"/"+str(fid)).status_code, 404)
        self.assertEqual(c.post(assigned, json={"entitlement_id": fid}).status_code, 201)
        self.assertEqual(c.delete(feature).status_code, 204)
        self.assertEqual(c.get(assigned).json(), [])
        self.assertEqual(c.delete(path).status_code, 409)
        self.assertEqual(c.get(path).status_code, 200)

    def test_application_boundaries(self):
        path, license_path, fid = self.resources()
        other, _, other_id = self.resources()
        self.assertEqual(self.c.post(license_path+"/entitlements", json={"entitlement_id": other_id}).status_code, 404)
        self.assertEqual(self.c.get(other+"/entitlements/"+str(fid)).status_code, 404)
        self.assertEqual(self.c.get(license_path.replace(path+"/", other+"/")).status_code, 404)

    def race(self, method, url, bodies):
        ready = Barrier(len(bodies), timeout=15)
        def send(body):
            with TestClient(app, headers=self.auth) as client:
                ready.wait()
                return client.request(method, url, json=body).status_code
        with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
            return sorted(pool.map(send, bodies))

    def test_concurrent_factor(self):
        import pyotp
        auth = {"username":"concurrentfactor","password":"random-example-password"}
        self.assertEqual(self.c.post("/register",json=dict(auth,email="factor@example.com")).status_code,201)
        token = self.c.post("/login",json=auth).json()["access_token"]
        self.c.headers["Authorization"] = "Bearer "+token
        setup = self.c.post("/me/2fa/setup",json={"password":auth["password"]}).json()
        proof = {"setup":setup["setup"],"code":pyotp.TOTP(setup["secret"]).now()}
        backup = self.c.post("/me/2fa/enable",json=proof).json()["backup_codes"][0]
        bodies = [dict(auth,code=backup)] * 2
        self.assertEqual(self.race("POST","/login",bodies),[200,401])

    def test_concurrent_assignment(self):
        _, path, fid = self.resources()
        results = self.race("POST", path+"/entitlements", [{"entitlement_id": fid}]*3)
        self.assertEqual(results, [201, 409, 409])
        self.assertEqual(len(self.c.get(path+"/entitlements").json()), 1)

    def test_concurrent_revocation(self):
        _, path, fid = self.resources()
        results = self.race("PATCH", path+"/status", [{"status": "revoked"}, {"status": "active"}])
        self.assertIn(results, ([200, 200], [200, 409]))
        self.assertEqual(self.c.get(path).json()["status"], "revoked")
        self.assertEqual(self.c.post(path+"/entitlements", json={"entitlement_id": fid}).status_code, 409)


if __name__ == "__main__":
    unittest.main(verbosity=2)
