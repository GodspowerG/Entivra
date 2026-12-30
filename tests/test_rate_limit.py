import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.rate_limit import RateLimitMiddleware, SlidingWindow


class WindowTests(unittest.TestCase):
    def test_rolling_expiration_and_rounding(self):
        clock = Mock(return_value=0)
        window = SlidingWindow(2, clock=clock)
        self.assertEqual(window.retry_after("a"), 0)
        clock.return_value = 20
        self.assertEqual(window.retry_after("a"), 0)
        clock.return_value = 59.8
        self.assertEqual(window.retry_after("a"), 1)
        clock.return_value = 60
        self.assertEqual(window.retry_after("a"), 0)
        self.assertEqual(window.retry_after("a"), 20)

    def test_capacity_preserves_active_limits_and_recovers(self):
        clock = Mock(return_value=0)
        window = SlidingWindow(1, capacity=1, clock=clock)
        self.assertEqual(window.retry_after("a"), 0)
        self.assertEqual(window.retry_after("b"), 60)
        self.assertEqual(window.retry_after("a"), 60)
        clock.return_value = 60
        self.assertEqual(window.retry_after("b"), 0)

    def test_parallel_requests_share_the_limit(self):
        window = SlidingWindow(10, clock=lambda: 0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(window.retry_after, ["a"] * 40))
        self.assertEqual(results.count(0), 10)
        self.assertEqual(results.count(60), 30)


class MiddlewareTests(unittest.TestCase):
    def test_independent_routes_and_clients(self):
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware)

        async def endpoint():
            return {"ok": True}

        limits = {"/register": 5, "/login": 10, "/licenses/verify": 60,
                  "/entitlements/verify": 60}
        for path in limits:
            app.post(path)(endpoint)
        app.get("/status")(endpoint)
        with TestClient(app, client=("192.0.2.1", 1234)) as client:
            for path, limit in limits.items():
                for _ in range(limit):
                    self.assertEqual(client.post(path).status_code, 200)
                blocked = client.post(path, headers={"X-Forwarded-For": "192.0.2.2"})
                self.assertEqual(blocked.status_code, 429)
                self.assertTrue(1 <= int(blocked.headers["Retry-After"]) <= 60)
                self.assertEqual(blocked.headers["Cache-Control"], "no-store")
            self.assertEqual(client.get("/status").status_code, 200)
        with TestClient(app, client=("192.0.2.2", 1234)) as other:
            self.assertEqual(other.post("/login").status_code, 200)
