from argparse import Namespace
from base64 import b64encode
from datetime import date
from hashlib import sha256
from time import time
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import jwt

from fintessera import oidc
from fintessera.api import create_app
from fintessera.cli import provision
from fintessera.db import database
from tests.test_access_preview import bearer, enroll
from tests.test_accounting import url


def test_oidc_code_flow_and_company_account_binding(url, monkeypatch):
    issuer = "https://issuer.example.test/synthetic"
    provider = oidc.Provider(issuer, issuer + "/authorize", issuer + "/token", issuer + "/jwks",
                             "https://books.example.test/api/books/auth/oidc/callback",
                             "books-fixture", "synthetic-client-secret")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update(kid="synthetic-key", use="sig", alg="RS256")
    attributes = {}
    attempt = {}

    def identity_provider(request):
        if str(request.url) == provider.jwks_url:
            return httpx.Response(200, json={"keys": [jwk]})
        assert str(request.url) == provider.token_url
        credentials = b64encode(b"books-fixture:synthetic-client-secret").decode()
        assert request.headers["authorization"] == "Basic " + credentials
        fields = parse_qs(request.content.decode())
        assert fields["code"] == ["synthetic-code"]
        assert fields["redirect_uri"] == [provider.redirect_uri]
        assert fields["grant_type"] == ["authorization_code"]
        assert [oidc.encode(sha256(fields["code_verifier"][0].encode()).digest())] == attempt["code_challenge"]
        now = int(time())
        claims = {"iss": issuer, "sub": "linked-reviewer", "aud": "books-fixture",
                  "iat": now, "exp": now + 90, "nonce": attempt["nonce"][0]}
        claims.update(attributes)
        signing_key = other_key if claims.get("sub") == "wrong-signature" else key
        id_token = jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "synthetic-key"})
        return httpx.Response(200, json={"id_token": id_token})

    monkeypatch.setattr(provider, "client", lambda: httpx.Client(transport=httpx.MockTransport(identity_provider)))
    engine, sessions = database(url)

    with TestClient(create_app(url, oidc_provider=provider)) as api:
        with sessions.begin() as db:
            home = provision(db, Namespace(name="Synthetic linked company", managed=True,
                             start=date(2026, 1, 1), end=date(2026, 12, 31)))["workspace"]
            enroll(db, home, "reviewer-user", "reviewer")
            oidc.manage(db, provider, home, "reviewer-user", "linked-reviewer", revoke=False)

        def begin():
            result = api.post("/auth/oidc/start").json()
            attempt.clear()
            attempt.update(parse_qs(urlsplit(result["authorization_url"]).query))
            assert attempt["code_challenge_method"] == ["S256"]
            assert attempt["scope"] == ["openid"]
            return {"state": attempt["state"][0], "browser_key": result["browser_key"],
                    "code": "synthetic-code", "issuer": issuer}

        callback = begin()
        assert api.post("/auth/oidc/complete", json={**callback, "browser_key": "x" * 43}).status_code == 401
        session = api.post("/auth/oidc/complete", json=callback)
        assert session.status_code == 200, session.text
        headers = bearer(session.json()["token"])
        identity = api.get("/workspace", headers=headers).json()
        assert (identity["id"], identity["user"], identity["role"]) == (home, "reviewer-user", "reader")
        assert api.post("/auth/oidc/complete", json=callback).status_code == 401
        for altered, status in [
            ({"sub": "wrong-signature"}, 401), ({"iss": issuer + "/other"}, 401),
            ({"aud": "different-client"}, 401), ({"exp": 1}, 401),
            ({"nonce": "different-attempt"}, 401), ({"sub": "unlinked-reviewer"}, 403),
        ]:
            attributes.update(altered)
            assert api.post("/auth/oidc/complete", json=begin()).status_code == status
            attributes.clear()
        with sessions.begin() as db:
            oidc.manage(db, provider, home, "reviewer-user", "linked-reviewer", revoke=True)
        assert api.get("/workspace", headers=headers).status_code == 401
    engine.dispose()
