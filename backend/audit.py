"""Structured security events with a fixed set of server-selected fields."""
from datetime import datetime, timezone
import json
import logging
from uuid import uuid4

from starlette.routing import get_route_path

from backend.rate_limit import LIMITS

logger = logging.getLogger("entivra.audit")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.propagate = False


class AuditMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        request_id = uuid4().hex
        status = 500

        async def capture(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            # Rate limiting can complete before routing. Never log a raw URL.
            route = getattr(scope.get("route"), "path", None)
            if not route and get_route_path(scope) in LIMITS:
                route = get_route_path(scope)
            if route not in ("/", "/status") or status >= 400:
                state = scope.get("state", {})
                targets = {}
                for key in ("application_id", "license_id", "entitlement_id"):
                    value = str(scope.get("path_params", {}).get(key, ""))
                    if value.isascii() and value.isdigit() and len(value) <= 10:
                        targets[key] = int(value)
                event = {
                    "resources": targets,
                    "time": datetime.now(timezone.utc).isoformat(),
                    "request_id": request_id,
                    "route": route or "unmatched",
                    "method": scope["method"] if scope["method"] in
                              ("GET", "POST", "PATCH", "DELETE", "OPTIONS", "HEAD") else "other",
                    "status": status,
                    "actor_id": state.get("actor_id"),
                    "result": "error" if status >= 500 else "rejected" if status >= 400
                              else state.get("decision", "success"),
                }
                logger.info(json.dumps(event, separators=(",", ":")))
