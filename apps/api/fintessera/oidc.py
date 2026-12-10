"""Confidential OIDC authorization-code client with explicit account binding."""

from base64 import urlsafe_b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from time import time
from typing import Annotated
from urllib.parse import quote_plus, urlencode

import httpx
import jwt
from pydantic import Field, SecretStr
from sqlalchemy import BigInteger, ForeignKeyConstraint, String, UniqueConstraint, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from . import access, ledger
from .models import Base, Workspace
from .schemas import Input

ATTEMPT_LIFETIME = 300


class Binding(Base):
    __tablename__ = "oidc_bindings"
    issuer: Mapped[str] = mapped_column(String(250), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    tenant: Mapped[str] = mapped_column(String(40))
    username: Mapped[str] = mapped_column(String(64))
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "username"], ["members.tenant", "members.name"]),
        UniqueConstraint("issuer", "tenant", "username"),
    )


class Attempt(Base):
    __tablename__ = "oidc_attempts"
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser_hash: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(43))
    verifier: Mapped[str] = mapped_column(String(43))
    expires: Mapped[int] = mapped_column(BigInteger, index=True)


class Callback(Input):
    state: Annotated[SecretStr, Field(min_length=43, max_length=43)]
    browser_key: Annotated[SecretStr, Field(min_length=43, max_length=43)]
    code: Annotated[SecretStr, Field(min_length=1, max_length=2048)]
    issuer: Annotated[str, Field(max_length=250)] | None = None


def https_url(value):
    parsed = httpx.URL(value)
    if (parsed.scheme != "https" or not parsed.host or parsed.userinfo
            or parsed.fragment or parsed.query or str(parsed) != value):
        raise RuntimeError("Configure canonical HTTPS OIDC URLs without query strings or fragments")
    return value


class Provider:
    def __init__(self, issuer, authorization_url, token_url, jwks_url, redirect_uri, client_id, client_secret):
        self.issuer = https_url(issuer)
        self.authorization_url = https_url(authorization_url)
        self.token_url = https_url(token_url)
        self.jwks_url = https_url(jwks_url)
        self.redirect_uri = https_url(redirect_uri)
        if (httpx.URL(redirect_uri).path != "/api/books/auth/oidc/callback"
                or not 1 <= len(issuer) <= 250 or not 1 <= len(client_id) <= 255 or not client_secret):
            raise RuntimeError("Configure a callback at /api/books/auth/oidc/callback and confidential client credentials")
        self.client_id = client_id
        self.client_secret = SecretStr(client_secret)

    @classmethod
    def from_environment(cls):
        issuer = os.environ.get("FINTESSERA_OIDC_ISSUER")
        if not issuer:
            return None
        try:
            names = ("AUTHORIZATION_URL", "TOKEN_URL", "JWKS_URL", "REDIRECT_URI", "CLIENT_ID")
            values = [os.environ[f"FINTESSERA_OIDC_{name}"] for name in names]
            secret_file = Path(os.environ["FINTESSERA_OIDC_SECRET_FILE"])
            return cls(issuer, *values, secret_file.read_text(encoding="utf-8").strip())
        except (KeyError, ValueError, OSError):
            raise RuntimeError("Complete the OIDC configuration and provide a readable client secret file") from None

    def client(self):
        return httpx.Client(timeout=5, trust_env=False, follow_redirects=False)

    def subject(self, callback, attempt):
        try:
            with self.client() as client:
                token = provider_json(client, "POST", self.token_url, auth=(
                    quote_plus(self.client_id), quote_plus(self.client_secret.get_secret_value())),
                    data={"grant_type": "authorization_code", "code": callback.code.get_secret_value(),
                          "redirect_uri": self.redirect_uri, "code_verifier": attempt.verifier})
                keys = provider_json(client, "GET", self.jwks_url)
            raw = token["id_token"]
            if type(raw) is not str or len(raw) > 16384:
                raise ValueError
            kid = jwt.get_unverified_header(raw)["kid"]
            if type(kid) is not str or not kid or len(kid) > 255:
                raise ValueError
            matching = [item for item in keys["keys"] if item.get("kid") == kid
                        and item.get("kty") == "RSA" and item.get("use", "sig") == "sig"
                        and item.get("alg", "RS256") == "RS256"]
            if len(matching) != 1:
                raise ValueError
            key = jwt.PyJWK.from_dict(matching[0], algorithm="RS256").key
            if key.key_size < 2048:
                raise ValueError
            claims = jwt.decode(raw, key, algorithms=["RS256"], issuer=self.issuer, audience=self.client_id,
                                options={"require": ["iss", "sub", "aud", "exp", "iat", "nonce"]})
            if claims["aud"] not in (self.client_id, [self.client_id]) or claims.get("azp", self.client_id) != self.client_id:
                raise ValueError
            if (type(claims["nonce"]) is not str or claims["nonce"] != attempt.nonce
                    or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                    or not 1 <= len(claims["sub"]) <= 255
                    or claims["iat"] < int(time()) - ATTEMPT_LIFETIME):
                raise ValueError
            if "at_hash" in claims:
                expected = encode(sha256(token["access_token"].encode("ascii")).digest()[:16])
                if not compare_digest(claims["at_hash"], expected):
                    raise ValueError
            return claims["sub"]
        except (httpx.HTTPError, jwt.PyJWTError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            raise ledger.LedgerError("Identity provider sign-in could not be verified", 401) from None


def provider_json(client, method, url, **kwargs):
    with client.stream(method, url, headers={"Accept": "application/json"}, **kwargs) as response:
        response.raise_for_status()
        buffer = bytearray()
        for chunk in response.iter_bytes(8192):
            buffer.extend(chunk)
            if len(buffer) > 131072:
                raise ValueError
    data = json.loads(buffer)
    if not isinstance(data, dict):
        raise ValueError
    return data


def encode(raw):
    return urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def begin(db, provider):
    state, browser_key, nonce, verifier = (token_urlsafe(32) for _ in range(4))
    now = int(time())
    db.execute(delete(Attempt).where(Attempt.expires <= now))
    db.add(Attempt(state_hash=ledger.token_hash(state), browser_hash=ledger.token_hash(browser_key),
                   nonce=nonce, verifier=verifier, expires=now + ATTEMPT_LIFETIME))
    query = urlencode({"response_type": "code", "client_id": provider.client_id, "scope": "openid",
                       "redirect_uri": provider.redirect_uri, "state": state, "nonce": nonce,
                       "code_challenge": encode(sha256(verifier.encode("ascii")).digest()),
                       "code_challenge_method": "S256"})
    return {"authorization_url": f"{provider.authorization_url}?{query}", "browser_key": browser_key}


def complete(db, provider, callback):
    if callback.issuer is not None and callback.issuer != provider.issuer:
        raise ledger.LedgerError("Identity provider sign-in could not be verified", 401)
    state_hash = ledger.token_hash(callback.state.get_secret_value())
    browser_hash = ledger.token_hash(callback.browser_key.get_secret_value())
    attempt = db.get(Attempt, state_hash)
    if (attempt is None or attempt.expires <= int(time())
            or not compare_digest(attempt.browser_hash, browser_hash)):
        raise ledger.LedgerError("Start a new identity provider sign-in", 401)
    subject = provider.subject(callback, attempt)
    used = db.execute(delete(Attempt).where(Attempt.state_hash == state_hash, Attempt.browser_hash == browser_hash,
                                           Attempt.expires > int(time())).returning(Attempt.state_hash)).scalar_one_or_none()
    if used is None:
        raise ledger.LedgerError("Start a new identity provider sign-in", 401)
    binding = db.get(Binding, (provider.issuer, subject))
    if not binding:
        raise ledger.LedgerError("No enabled company membership is linked to this identity", 403)
    tenant, username = binding.tenant, binding.username
    revision = ledger.lock_workspace(db, tenant)
    # Check again after locking because the operator may have revoked the binding.
    member = db.get(access.Member, (tenant, username))
    current = db.get(Binding, (provider.issuer, subject), populate_existing=True)
    if (member is None or not member.enabled or current is None
            or (current.tenant, current.username) != (tenant, username)):
        raise ledger.LedgerError("No enabled company membership is linked to this identity", 403)
    credential = access.issue(db, member, "browser", access.SESSION_LIFETIME, revision)
    return credential


def manage(db, provider, tenant, username, subject, *, revoke):
    if not 1 <= len(subject) <= 255 or not subject.isascii() or not subject.isprintable():
        raise ledger.LedgerError("Supply the exact subject identifier issued by the configured provider")
    workspace = db.get(Workspace, tenant)
    if workspace is None or workspace.synthetic:
        raise ledger.LedgerError("Select an existing private company", 404)
    revision = ledger.lock_workspace(db, tenant)
    member = db.get(access.Member, (tenant, username))
    if member is None or (not revoke and not member.enabled):
        raise ledger.LedgerError("Select an existing managed company member", 404)
    binding = db.get(Binding, (provider.issuer, subject))
    operator = access.Principal(tenant, "local-database-operator", "reader", "", "operator", "administrator")
    if revoke:
        if binding is None or (binding.tenant, binding.username) != (tenant, username):
            raise ledger.LedgerError("The member has no such identity provider binding", 404)
        db.delete(binding)
        db.execute(update(access.AccessSession).where(
            access.AccessSession.tenant == tenant, access.AccessSession.member == username,
            access.AccessSession.kind == "browser", access.AccessSession.revoked_at.is_(None),
        ).values(revoked_at=int(time())))
    else:
        if binding is not None or db.scalar(select(Binding).where(
            Binding.issuer == provider.issuer, Binding.tenant == tenant, Binding.username == username
        )):
            raise ledger.LedgerError("An identity provider binding already exists", 409)
        db.add(Binding(issuer=provider.issuer, subject=subject, tenant=tenant, username=username))
        try:
            db.flush()
        except IntegrityError:
            raise ledger.LedgerError("An identity provider binding already exists", 409) from None
    ledger.audit(db, operator, revision, "oidc_binding_revoked" if revoke else "oidc_binding_linked", username)
    return {"workspace": tenant, "username": username, "linked": not revoke}
