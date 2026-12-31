"""Single-process request limits for public API writes and checks."""
from collections import OrderedDict, deque
from math import ceil
from threading import Lock
from time import monotonic

from starlette.responses import JSONResponse
from starlette.routing import get_route_path
from starlette.types import ASGIApp, Receive, Scope, Send

LIMITS = {
    "/password/request": 3,
    "/password/reset": 5,
    "/login": 10,
    "/me/2fa/setup": 5,
    "/me/2fa/enable": 5,
    "/me/2fa/disable": 5,
    "/me/delete": 5,
    "/me/email/request": 3,
    "/me/email/confirm": 5,
    "/me/password": 5,
    "/register": 5,
    "/licenses/verify": 60,
    "/entitlements/verify": 60,
}


class SlidingWindow:
    def __init__(self, limit, *, clock=monotonic, capacity=10000):
        self.limit = limit
        self.clock = clock
        self.capacity = capacity
        self.clients = OrderedDict()
        self.lock = Lock()

    def retry_after(self, host: str) -> int:
        """Reserve one request, or return the wait in whole seconds."""
        with self.lock:
            now = self.clock()
            cutoff = now - 60
            # Last accepted request determines when a client can be discarded.
            while self.clients and next(iter(self.clients.values()))[-1] <= cutoff:
                self.clients.popitem(last=False)

            if host not in self.clients:
                if len(self.clients) >= self.capacity:
                    oldest = next(iter(self.clients.values()))[-1]
                    return max(1, ceil(oldest - cutoff))
                self.clients[host] = deque()

            times = self.clients[host]
            while times and times[0] <= cutoff:
                times.popleft()
            if len(times) >= self.limit:
                return max(1, ceil(times[0] - cutoff))
            times.append(now)
            self.clients.move_to_end(host)
            return 0


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.windows = {path: SlidingWindow(limit) for path, limit in LIMITS.items()}

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http" and scope["method"] == "POST":
            window = self.windows.get(get_route_path(scope))
            if window is not None:
                # Proxy trust belongs in the ASGI server configuration.
                client = scope.get("client")
                wait = window.retry_after(client[0] if client else "unknown")
                if wait:
                    response = JSONResponse(
                        {"detail": "Too many requests. Please try again later."},
                        status_code=429,
                        headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
                    )
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)
