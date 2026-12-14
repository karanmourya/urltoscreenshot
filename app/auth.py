"""API-key auth.

Keys come from the API_KEYS setting (comma-separated), so you can hand out one
key per app or per person and revoke one without touching the others. Clients
send a key either way:

    Authorization: Bearer <key>
    X-API-Key: <key>

Each key gets its own rate-limit bucket. Keys are compared in constant time and
never logged; a short hash (key_id) identifies them instead.
"""
import hashlib
import hmac

from fastapi import Request, Security
from fastapi.security import APIKeyHeader, HTTPBearer

from app import config


class AuthError(Exception):
    """Raised when no valid API key is supplied."""


def presented_key(request: Request) -> str | None:
    """The key the client sent, from Authorization: Bearer or X-API-Key.

    On /mcp only, ?key=<key> in the URL works too, for MCP clients that take
    nothing but a URL. Headers are better: URLs end up in access logs."""
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and value.strip():
        return value.strip()
    header = request.headers.get("x-api-key", "").strip()
    if header:
        return header
    if request.url.path.startswith("/mcp"):
        return request.query_params.get("key", "").strip() or None
    return None


def key_id(key: str) -> str:
    """Stable, non-reversible id for a key: safe for logs and rate-limit buckets."""
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def is_valid_key(key: str) -> bool:
    # Check every configured key so timing doesn't reveal which one matched.
    matched = False
    for candidate in config.API_KEYS:
        matched |= hmac.compare_digest(key.encode(), candidate.encode())
    return matched


async def require_api_key(request: Request) -> str:
    """Return the caller's rate-limit bucket id, or raise AuthError.

    Reads headers from request.headers so the rate-limit middleware can call it
    directly with just the Request.
    """
    key = presented_key(request)
    if key and is_valid_key(key):
        return f"key:{key_id(key)}"
    raise AuthError()


# Declared only so /docs shows an "Authorize" button for both ways of sending
# a key. auto_error=False: require_api_key does the actual checking.
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="Bearer",
                            description="Authorization: Bearer <your API key>")
header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False, scheme_name="X-API-Key",
                              description="X-API-Key: <your API key>")


async def api_key_dependency(request: Request,
                             _bearer=Security(bearer_scheme),
                             _header=Security(header_scheme)) -> str:
    """FastAPI dependency for every /v1 route."""
    return await require_api_key(request)
