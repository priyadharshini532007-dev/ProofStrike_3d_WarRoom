"""
app/security.py - HTTP hardening for the Proofstrike API.

SecurityHeaders  adds nosniff, no framing, no referrer, a deny-all CSP and cross-origin isolation to every API response
                 (the API serves JSON and images only, never pages), no-store on everything under /api so session-bound
                 data is not cached, and HSTS when served over HTTPS.
OriginCheck      cross-site request forgery defence in depth (the session cookie is already SameSite=Strict): a request
                 that changes state (POST / PUT / PATCH / DELETE) and names an Origin outside the allowed hosts -> 403.
RateLimit        a per-client sliding window over write requests (POST / DELETE): a general limit, and a tighter one on
                 POST /api/runs, which starts the detector and the agents. A client is its IP address, so dropping or
                 changing the session cookie does not reset the count.
                 Over the limit -> 429 with Retry-After. In memory, per process: enough for a local single-user app.
Upload checks    read_bounded() reads at most `limit` bytes (an oversize upload is refused without being held in memory),
                 is_image() checks PNG / JPEG magic bytes rather than trusting the file name or the client's content type.
allowed_hosts() lists the Host names the API accepts (a defence against DNS rebinding).
Limits can be changed with PROOFSTRIKE_RATE_WRITES and PROOFSTRIKE_RATE_RUNS (requests per minute).
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlsplit

from fastapi import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

MAX_SCREENSHOT = 15 * 1024 * 1024
MAX_VIDEO = 200 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


def allowed_hosts() -> list[str]:
    """Host names the API answers to. A page on another site that points its own name at 127.0.0.1 (DNS rebinding)
    sends that name as Host and is refused. Set PROOFSTRIKE_ALLOWED_HOSTS (comma separated) to serve another name."""
    return [h.strip() for h in os.environ.get("PROOFSTRIKE_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]


HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class SecurityHeaders(BaseHTTPMiddleware):
    """Adds the security headers to every response."""
    async def dispatch(self, request: Request, call_next):
        """Run the request, then add the headers (and HSTS over HTTPS)."""
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.startswith("/api") and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        if request.url.scheme == "https" or os.environ.get("PROOFSTRIKE_SECURE_COOKIES") == "1":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def origin_allowed(origin: str) -> bool:
    """An Origin header is accepted when its host name is one the API answers to (allowed_hosts(), "*.example.com"
    patterns included). "null" (sandboxed frames, file pages) and malformed values are refused."""
    host = urlsplit(origin).hostname if origin != "null" else None
    if not host:
        return False
    for allowed in allowed_hosts():
        if allowed == "*" or host == allowed or (allowed.startswith("*.") and host.endswith(allowed[1:])):
            return True
    return False


class OriginCheck(BaseHTTPMiddleware):
    """Refuses a state-changing request from a page on another site. Requests without an Origin header (command-line
    clients, the test client) go on to the normal session checks; browsers always send Origin on cross-site writes."""

    async def dispatch(self, request: Request, call_next):
        """Refuse a cross-site state-changing request; pass everything else on."""
        origin = request.headers.get("origin")
        if request.method in UNSAFE_METHODS and origin is not None and not origin_allowed(origin):
            return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
        return await call_next(request)


class RateLimit(BaseHTTPMiddleware):
    """A sliding one-minute window of write requests per client IP address; over the limit -> 429."""
    def __init__(self, app, writes_per_min: int | None = None, runs_per_min: int | None = None):
        super().__init__(app)
        self.limits = {
            "write": writes_per_min or int(os.environ.get("PROOFSTRIKE_RATE_WRITES", "240")),
            "run": runs_per_min or int(os.environ.get("PROOFSTRIKE_RATE_RUNS", "20")),
        }
        self.hits: dict[tuple[str, str], deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def _client(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def _over(self, bucket: str, client: str, now: float) -> float | None:
        q = self.hits[(bucket, client)]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.limits[bucket]:
            return 60 - (now - q[0])
        q.append(now)
        return None

    async def dispatch(self, request: Request, call_next):
        """Count the request against its client's window and refuse it once the window is full."""
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            client, now = self._client(request), time.monotonic()
            buckets = ["write"] + (["run"] if request.url.path == "/api/runs" and request.method == "POST" else [])
            with self.lock:
                for b in buckets:
                    wait = self._over(b, client, now)
                    if wait is not None:
                        return JSONResponse({"detail": f"too many requests: limit {self.limits[b]} per minute"},
                                            status_code=429, headers={"Retry-After": str(max(1, int(wait) + 1))})
        return await call_next(request)


def read_bounded(upload, limit: int, what: str) -> bytes:
    """Read an upload up to `limit` bytes; a larger file is refused (413) without being held in memory."""
    data = upload.file.read(limit + 1)
    if not data:
        raise HTTPException(422, f"{what} is empty")
    if len(data) > limit:
        raise HTTPException(413, f"{what} is larger than {limit // (1024 * 1024)} MB")
    return data


def is_image(data: bytes) -> bool:
    """Whether the bytes start with a PNG or JPEG signature (the file name and content type are not trusted)."""
    return data.startswith(PNG_MAGIC) or data.startswith(JPEG_MAGIC)
