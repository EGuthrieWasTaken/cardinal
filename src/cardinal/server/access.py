"""Who may talk to the server: loopback only, a bearer token, or a verified access proxy.

There are no accounts. Access control belongs to the deployment:

* loopback (default) — the service listens on 127.0.0.1 and asks for nothing;
* token — every request needs `Authorization: Bearer <token>`, or the cookie a browser receives
  once by opening `/pair#<token>` (the fragment never reaches a server log);
* trusted proxy — every request must carry a valid `Cf-Access-Jwt-Assertion`, checked against
  the team's signing keys, so a request that bypasses the tunnel is refused.

`/healthz` never needs credentials and never reveals content.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from typing import Any

import jwt
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from .settings import Settings, SettingsError

COOKIE_NAME = "cardinal_pair"
COOKIE_MAX_AGE = 400 * 24 * 3600  # browsers cap cookie lifetimes at about 400 days
ASSERTION_HEADER = "cf-access-jwt-assertion"

# Reachable without credentials. Everything else needs the configured access mode.
OPEN_ROUTES_ANY_MODE = {("GET", "/healthz"), ("HEAD", "/healthz")}
OPEN_ROUTES_TOKEN_MODE = {("GET", "/pair"), ("HEAD", "/pair"), ("POST", "/api/pair")}


def token_cookie_value(token: str) -> str:
    """What a paired browser holds: an HMAC of the token, never the token itself.

    Rotating `CARDINAL_TOKEN` changes this value, so every earlier pairing stops working.
    """
    return hmac.new(token.encode("utf-8"), b"cardinal-pairing-cookie-v1", hashlib.sha256).hexdigest()


def token_matches(token: str, candidate: str | None) -> bool:
    return bool(candidate) and hmac.compare_digest(token.encode("utf-8"), candidate.encode("utf-8"))


def _cookies(headers: Headers) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in headers.get("cookie", "").split(";"):
        name, _, value = part.strip().partition("=")
        if name:
            out[name] = value
    return out


def bearer(headers: Headers) -> str | None:
    value = headers.get("authorization", "")
    scheme, _, rest = value.partition(" ")
    return rest.strip() if scheme.lower() == "bearer" and rest.strip() else None


# -- trusted proxy assertions ---------------------------------------------------------------

def normalise_team_domain(value: str) -> str:
    """`team`, `team.cloudflareaccess.com` or `https://team.cloudflareaccess.com/` → the host."""
    host = value.strip().removeprefix("https://").removeprefix("http://").strip("/")
    if "." not in host:
        host += ".cloudflareaccess.com"
    return host


class AssertionVerifier:
    """Checks the proxy's signed assertion: signature, issuer, audience and expiry."""

    def __init__(self, team_domain: str, audience: str, keys: str | None = None):
        self.domain = normalise_team_domain(team_domain)
        self.issuer = f"https://{self.domain}"
        self.audience = audience
        self._keyset: jwt.PyJWKSet | None = None
        self._client: jwt.PyJWKClient | None = None
        if keys:
            self._keyset = jwt.PyJWKSet.from_dict(_load_jwks(keys))
        else:
            self._client = jwt.PyJWKClient(
                f"{self.issuer}/cdn-cgi/access/certs", cache_keys=True, lifespan=3600, timeout=5
            )

    def _signing_key(self, token: str) -> Any:
        if self._keyset is not None:
            kid = jwt.get_unverified_header(token).get("kid")
            for key in self._keyset.keys:
                if key.key_id == kid:
                    return key.key
            raise jwt.PyJWTError("assertion was signed with an unknown key")
        assert self._client is not None
        return self._client.get_signing_key_from_jwt(token).key

    def verify(self, token: str) -> dict[str, Any] | None:
        """The assertion's claims if it is valid, else None."""
        try:
            return jwt.decode(
                token,
                self._signing_key(token),
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                leeway=30,
                options={"require": ["exp", "aud", "iss"]},
            )
        except (jwt.PyJWTError, ValueError, OSError):
            return None


def _load_jwks(value: str) -> dict[str, Any]:
    text = value.strip()
    try:
        if not text.startswith("{"):
            text = Path(text).read_text(encoding="utf-8")
        data = json.loads(text)
        if not isinstance(data, dict) or not data.get("keys"):
            raise ValueError("no `keys` list")
        return data
    except (OSError, ValueError) as exc:
        raise SettingsError(
            f"CARDINAL_ACCESS_KEYS is neither a JWKS document nor a readable file holding one ({exc})."
        ) from exc


def make_verifier(settings: Settings) -> AssertionVerifier | None:
    if settings.access_mode != "proxy":
        return None
    assert settings.access_team_domain and settings.access_audience  # checked by Settings.validate
    return AssertionVerifier(settings.access_team_domain, settings.access_audience, settings.access_keys)


# -- the middleware -------------------------------------------------------------------------

PAIR_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Pair this browser · Cardinal</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:32rem;margin:15vh auto;padding:0 1rem;color:#1b1b1f}
code{background:#eee;padding:.1em .3em;border-radius:3px}@media(prefers-color-scheme:dark){body{background:#16161a;color:#e6e6ea}code{background:#2a2a30}}</style>
</head><body><h1>Pair this browser</h1><p id="msg">Pairing…</p>
<script>
(function () {
  var msg = document.getElementById('msg');
  var token = decodeURIComponent(location.hash.slice(1));
  history.replaceState(null, '', location.pathname);
  if (!token) { msg.innerHTML = 'Open the pairing link, <code>/pair#&lt;your token&gt;</code>, once on each browser or device.'; return; }
  fetch('/api/pair', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ token: token }), credentials: 'same-origin' })
    .then(function (r) { if (r.ok) { location.replace('/'); } else { msg.textContent = 'That token was not accepted. Check it against CARDINAL_TOKEN on the server.'; } })
    .catch(function () { msg.textContent = 'Could not reach the server.'; });
})();
</script></body></html>
"""


def _unauthorized(mode: str, wants_html: bool) -> Response:
    if mode == "token":
        detail = "Unauthorized. Send `Authorization: Bearer <token>`, or open /pair#<token> once in this browser."
        headers = {"WWW-Authenticate": 'Bearer realm="cardinal"'}
    else:
        detail = "Unauthorized. This service only answers requests that carry a valid access assertion."
        headers = {}
    if wants_html:
        body = f"<!doctype html><meta charset=utf-8><title>Unauthorized</title><p>{detail}</p>"
        return HTMLResponse(body, status_code=401, headers=headers)
    return JSONResponse({"detail": detail}, status_code=401, headers=headers)


class AccessMiddleware:
    """Pure ASGI, so streaming responses (MCP, from M2) pass through untouched."""

    def __init__(self, app: ASGIApp, settings: Settings, verifier: AssertionVerifier | None = None):
        self.app = app
        self.settings = settings
        self.verifier = verifier
        self.mode = settings.access_mode
        self._cookie = token_cookie_value(settings.token) if settings.token else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        method = scope.get("method", "GET")
        route = (method, scope["path"])
        if scope["type"] == "http" and (
            route in OPEN_ROUTES_ANY_MODE or (self.mode == "token" and route in OPEN_ROUTES_TOKEN_MODE)
        ):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if self.mode == "loopback" or await self._allowed(headers):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        wants_html = "text/html" in headers.get("accept", "") and method in ("GET", "HEAD")
        response = _unauthorized(self.mode, wants_html)
        await response(scope, receive, send)

    async def _allowed(self, headers: Headers) -> bool:
        if self.mode == "token":
            token = self.settings.token or ""
            if token_matches(token, bearer(headers)):
                return True
            return token_matches(self._cookie or "", _cookies(headers).get(COOKIE_NAME))
        assertion = headers.get(ASSERTION_HEADER)
        if not assertion or self.verifier is None:
            return False
        return await run_in_threadpool(self.verifier.verify, assertion) is not None


def pair_response(settings: Settings, token: str | None, secure: bool) -> Response:
    """Answer the pairing POST: set the long-lived cookie, or refuse."""
    if not settings.token or not token_matches(settings.token, token):
        return PlainTextResponse("That token was not accepted.", status_code=401)
    response = Response(status_code=204)
    response.set_cookie(
        COOKIE_NAME,
        token_cookie_value(settings.token),
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="strict",
        secure=secure,
        path="/",
    )
    return response
