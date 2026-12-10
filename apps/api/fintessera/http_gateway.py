"""Loopback Streamable HTTP for managed workspace reader credentials."""

from contextlib import contextmanager
import re

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from . import access, ledger
from .db import database
from .gateway import tools_for


def reader_application(sessions):
    mcp = FastMCP("FinTessera", stateless_http=True, json_response=True, max_request_body_size=128 * 1024,
                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

    @contextmanager
    def read():
        request = mcp.get_context().request_context.request
        tenant = getattr(request.state, "fintessera_tenant", None) if request is not None else None
        if tenant is None:
            raise ledger.LedgerError("A workspace reader credential is required", 401)
        with sessions() as db:
            yield db, tenant

    tools_for(mcp, read)
    return mcp.streamable_http_app()


def http_app(port=8089, *, url=None):
    _, sessions = database(url)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{host}" for host in hosts}
    application = reader_application(sessions)

    def principal(token):
        with sessions() as db:
            return access.session_principal(db, ledger.token_hash(token), api_only=True)

    async def guarded(scope, receive, send):
        if scope["type"] != "http":
            await application(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host = headers.getlist("host")
        origin = headers.getlist("origin")
        if (len(host) != 1 or host[0] not in hosts
                or (origin and (len(origin) != 1 or origin[0] not in origins))):
            response = JSONResponse({"detail": "MCP origin or host rejected"}, status_code=403)
        else:
            authorization = headers.getlist("authorization")
            token = re.fullmatch(r"Bearer ([A-Za-z0-9_-]{1,160})", authorization[0], re.I) if len(authorization) == 1 else None
            actor = await run_in_threadpool(principal, token[1]) if token else None
            if actor is None:
                response = JSONResponse({"detail": "A workspace reader credential is required"}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
            elif actor.scope != "read" or actor.role != "reader":
                response = JSONResponse({"detail": "MCP HTTP requires a read-scoped credential"}, status_code=403)
            else:
                scope.setdefault("state", {})["fintessera_tenant"] = actor.tenant

                async def prevent_cache(message):
                    if message["type"] == "http.response.start":
                        message["headers"] = [*message.get("headers", ()), (b"cache-control", b"no-store")]
                    await send(message)

                await application(scope, receive, prevent_cache)
                return
        response.headers["Cache-Control"] = "no-store"
        await response(scope, receive, send)

    return guarded
