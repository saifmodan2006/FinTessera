"""Opt-in OAuth resource server for the FinTessera read-only MCP catalog."""

import logging
import os
from pathlib import Path
import re
from threading import BoundedSemaphore, Lock
from time import monotonic, time
from urllib.parse import quote_plus

import httpx
from pydantic import SecretStr
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .access import Member
from .db import database
from .http_gateway import reader_application
from .oidc import Binding, https_url, provider_json

READ_SCOPE = "fintessera:read"
METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
logger = logging.getLogger("uvicorn.error.fintessera.remote_mcp")


class OAuthResource:
    def __init__(self, resource, issuer, introspection_url, client_id, client_secret):
        self.resource = https_url(resource)
        url = httpx.URL(resource)
        if url.path != "/mcp" or any(value in resource for value in ('"', "\\", "\n", "\r")):
            raise RuntimeError("Configure the canonical HTTPS MCP resource URL ending in /mcp")
        self.host = url.netloc.decode("ascii")
        self.origin = f"https://{self.host}"
        self.issuer = https_url(issuer)
        self.introspection_url = https_url(introspection_url)
        if not client_id or not client_secret:
            raise RuntimeError("Configure dedicated OAuth introspection client credentials")
        self.client_id = client_id
        self.client_secret = SecretStr(client_secret)
        self.capacity = BoundedSemaphore(12)

    @classmethod
    def from_environment(cls):
        try:
            names = ("FINTESSERA_MCP_REMOTE_URL", "FINTESSERA_OIDC_ISSUER",
                     "FINTESSERA_MCP_INTROSPECTION_URL", "FINTESSERA_MCP_INTROSPECTION_ID")
            values = [os.environ[name] for name in names]
            path = Path(os.environ["FINTESSERA_MCP_INTROSPECTION_SECRET_FILE"])
            return cls(*values, path.read_text(encoding="utf-8").strip())
        except (KeyError, ValueError, OSError):
            raise RuntimeError("Configure the remote MCP HTTPS resource and its OAuth introspection credentials") from None

    def client(self):
        return httpx.Client(timeout=5, follow_redirects=False, trust_env=False)

    def authenticate(self, token, sessions):
        if not self.capacity.acquire(blocking=False):
            return "temporarily_unavailable", None
        try:
            with self.client() as client:
                claims = provider_json(client, "POST", self.introspection_url,
                                       auth=(quote_plus(self.client_id), quote_plus(self.client_secret.get_secret_value())),
                                       data={"token": token, "token_type_hint": "access_token"})
        except (httpx.HTTPError, ValueError):
            return "temporarily_unavailable", None
        finally:
            self.capacity.release()
        now = int(time())
        subject = claims.get("sub")
        if (claims.get("active") is not True or claims.get("iss") != self.issuer
                or claims.get("aud") not in (self.resource, [self.resource])
                or claims.get("resource", self.resource) != self.resource
                or str(claims.get("token_type", "")).lower() != "bearer"
                or type(claims.get("exp")) is not int or claims["exp"] <= now
                or type(claims.get("nbf", 0)) is not int or claims.get("nbf", 0) > now
                or type(subject) is not str or not 1 <= len(subject) <= 255):
            return "invalid_token", None
        scope = claims.get("scope")
        if type(scope) is not str or READ_SCOPE not in scope.split(" "):
            return "insufficient_scope", None
        with sessions() as db:
            binding = db.get(Binding, (self.issuer, subject))
            member = db.get(Member, (binding.tenant, binding.username)) if binding else None
            return (None, member.tenant) if member and member.enabled else ("invalid_token", None)


class RequestRate:
    def __init__(self):
        self.until = 0
        self.total = 0
        self.peers = {}
        self.lock = Lock()

    def take(self, peer):
        now = monotonic()
        with self.lock:
            if now >= self.until:
                self.until = now + 60
                self.peers.clear()
                self.total = 0
            count = self.peers.get(peer, 0)
            if count >= 240 or self.total >= 2400:
                return False
            self.peers[peer] = count + 1
            self.total += 1
            return True


def remote_app(settings, *, url=None):
    _, sessions = database(url)
    application = reader_application(sessions)
    metadata_url = settings.origin + METADATA_PATH
    rate = RequestRate()
    metadata = {"resource": settings.resource, "authorization_servers": [settings.issuer],
                "scopes_supported": [READ_SCOPE], "bearer_methods_supported": ["header"]}

    def reject(error, status):
        logger.info("oauth_resource_request outcome=%s", error)
        headers = {}
        if error in ("invalid_token", "insufficient_scope"):
            headers["WWW-Authenticate"] = (
                f'Bearer error="{error}", resource_metadata="{metadata_url}", scope="{READ_SCOPE}"'
            )
        if status in (429, 503):
            headers["Retry-After"] = "60" if status == 429 else "5"
        return JSONResponse({"error": error}, status_code=status, headers=headers)

    async def guarded(scope, receive, send):
        if scope["type"] != "http":
            await application(scope, receive, send)
            return

        async def no_store(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", ()), (b"cache-control", b"no-store")]
            await send(message)

        headers = Headers(scope=scope)
        origins = headers.getlist("origin")
        if (scope["scheme"] != "https" or headers.getlist("host") != [settings.host]
                or (origins and origins != [settings.origin])):
            response = reject("invalid_origin_or_host", 403)
        elif not rate.take((scope.get("client") or ("unknown",))[0]):
            response = reject("rate_limited", 429)
        elif scope["path"] == METADATA_PATH and scope["method"] == "GET":
            response = JSONResponse(metadata)
        elif scope["path"] != "/mcp":
            response = JSONResponse({"error": "not_found"}, status_code=404)
        else:
            authorization = headers.getlist("authorization")
            match = (re.fullmatch(r"Bearer ([A-Za-z0-9._~+/-]{1,8192}={0,2})", authorization[0], re.I)
                     if len(authorization) == 1 else None)
            error, tenant = (await run_in_threadpool(settings.authenticate, match[1], sessions)
                             if match else ("invalid_token", None))
            if tenant:
                logger.info("oauth_resource_request outcome=authorized")
                scope.setdefault("state", {})["fintessera_tenant"] = tenant
                await application(scope, receive, no_store)
                return
            statuses = {"invalid_token": 401, "insufficient_scope": 403, "temporarily_unavailable": 503}
            response = reject(error, statuses[error])
        await response(scope, receive, no_store)

    return guarded
