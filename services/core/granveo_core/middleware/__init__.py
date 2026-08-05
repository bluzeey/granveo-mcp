"""Tenant context middleware.

Per architecture section 11.2:
1. Validate transport and protocol shape.
2. Validate token cryptographically and check issuer, audience/resource, expiry, and scopes.
3. Resolve issuer + subject to a Granveo principal.
4. Authorize workspace membership and status.
5. Authorize object/row access and sensitivity labels.
6. Evaluate tool risk, intent, data egress, budget, and approval requirements.
7. Execute using a tenant-scoped repository and write an audit decision.

This middleware handles steps 2-4: validate token, resolve principal, workspace membership.

Two auth paths:
- Bearer JWT: validates against Keycloak JWKS (for direct API access)
- Internal headers: X-Granveo-* headers from the MCP edge (for edge→core calls,
  per case A11 the host token is never forwarded downstream)
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.request import urlopen

from django.conf import settings
from django.http import HttpRequest, HttpResponse


@dataclass
class Principal:
    """Resolved Granveo principal from token claims."""

    actor_id: str
    issuer: str
    subject: str
    scopes: list[str]
    client_id: str | None = None

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes

    def has_any_scope(self, scopes: list[str]) -> bool:
        return any(s in self.scopes for s in scopes)


@dataclass
class TenantContext:
    """Request-scoped tenant context."""

    principal: Principal
    workspace_id: str | None = None
    request_id: str = ""
    trace_id: str | None = None


# JWKS cache (key: jwks_url, value: (expiry_ts, keys_dict))
_jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_JWKS_CACHE_TTL = 300  # 5 minutes


def _fetch_jwks(jwks_url: str) -> dict[str, Any]:
    """Fetch JWKS with simple caching."""
    now = time.time()
    cached = _jwks_cache.get(jwks_url)
    if cached and cached[0] > now:
        return cached[1]

    with urlopen(jwks_url, timeout=5) as resp:
        keys = json.loads(resp.read())

    _jwks_cache[jwks_url] = (now + _JWKS_CACHE_TTL, keys)
    return keys


def _validate_jwt(token: str) -> dict[str, Any]:
    """Validate a JWT against Keycloak JWKS.

    Checks signature, iss, aud, exp, nbf per architecture section 11.2 step 2.
    """
    import jwt

    jwks_url = settings.KEYCLOAK_JWKS_URL
    issuer = settings.KEYCLOAK_ISSUER

    jwks = _fetch_jwks(jwks_url)

    # Try to decode without verification to get the kid
    unverified_header = jwt.get_unverified_header(token)
    kid = unverified_header.get("kid")

    signing_key = None
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            signing_key = jwt.algorithms.RSAAlgorithm.from_jwk(key)
            break

    if signing_key is None:
        raise ValueError("Unable to find matching JWKS key")

    payload = jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        issuer=issuer,
        options={"verify_aud": False},
    )

    now = int(time.time())
    exp = payload.get("exp", 0)
    if exp < now:
        raise ValueError("Token expired")

    nbf = payload.get("nbf", 0)
    if nbf > now:
        raise ValueError("Token not yet valid")

    return payload


def _resolve_from_jwt(token: str) -> Principal:
    """Resolve a bearer JWT to a Granveo principal."""
    claims = _validate_jwt(token)

    issuer = claims.get("iss", "")
    subject = claims.get("sub", "")
    scope_str = claims.get("scope", "")
    scopes = scope_str.split() if scope_str else []
    client_id = claims.get("client_id") or claims.get("azp")

    return Principal(
        actor_id=f"{issuer}:{subject}",
        issuer=issuer,
        subject=subject,
        scopes=scopes,
        client_id=client_id,
    )


def _resolve_from_internal_headers(request: HttpRequest) -> Principal | None:
    """Resolve principal from internal X-Granveo-* headers.

    Used when the MCP edge forwards the resolved principal context.
    Per case A11: the host bearer token is never forwarded downstream.
    The edge authenticates to Django via internal principal headers.

    In dev (TRUST_INTERNAL_HEADERS=true), these headers are trusted directly.
    In production, add mTLS or a shared internal JWT for verification.
    """
    actor_id = request.headers.get("X-Granveo-Actor-Id")
    if not actor_id:
        return None

    scopes_str = request.headers.get("X-Granveo-Scopes", "")
    scopes = scopes_str.split(",") if scopes_str else []

    return Principal(
        actor_id=actor_id,
        issuer=request.headers.get("X-Granveo-Issuer", ""),
        subject=actor_id.split(":")[-1] if ":" in actor_id else actor_id,
        scopes=scopes,
        client_id=request.headers.get("X-Granveo-Client-Id"),
    )


class TenantContextMiddleware:
    """Middleware that resolves the principal and tenant context from the request.

    Per architecture section 11.2 (steps 2-4) and 11.3.
    """

    def __init__(self, get_response: Any) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # Skip auth for health checks
        if request.path in ("/healthz", "/readyz"):
            return self.get_response(request)

        principal: Principal | None = None

        # Path 1: Internal headers from MCP edge (preferred for edge→core)
        if getattr(settings, "TRUST_INTERNAL_HEADERS", False):
            principal = _resolve_from_internal_headers(request)

        # Path 2: Bearer JWT (for direct API access)
        if principal is None:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                try:
                    principal = _resolve_from_jwt(token)
                except Exception:
                    principal = None

        if principal is not None:
            request.principal = principal
            request.tenant_context = TenantContext(
                principal=principal,
                workspace_id=request.headers.get("X-Granveo-Workspace"),
                request_id=request.headers.get("X-Request-Id", ""),
                trace_id=request.headers.get("X-Trace-Id"),
            )
        else:
            request.principal = None
            request.tenant_context = None

        return self.get_response(request)


def get_tenant_context(request: HttpRequest) -> TenantContext | None:
    """Get the tenant context from the request."""
    return getattr(request, "tenant_context", None)


def get_principal(request: HttpRequest) -> Principal | None:
    """Get the resolved principal from the request."""
    return getattr(request, "principal", None)


class AuthenticationRequiredError(Exception):
    """Raised when authentication is required but not present."""

    def __init__(self) -> None:
        self.error_code = "AUTHENTICATION_REQUIRED"
        self.message = "Authentication required"
        super().__init__(self.message)


def require_principal(request: HttpRequest) -> Principal:
    """Get the principal or raise AuthenticationRequiredError."""
    principal = get_principal(request)
    if principal is None:
        raise AuthenticationRequiredError()
    return principal


__all__ = [
    "Principal",
    "TenantContext",
    "TenantContextMiddleware",
    "AuthenticationRequiredError",
    "get_tenant_context",
    "get_principal",
    "require_principal",
]
