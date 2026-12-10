# OpenID Connect company sign-in

OIDC sign-in is enabled when `FINTESSERA_OIDC_ISSUER` is configured. Use one confidential client registration per deployment. The provider must support Authorization Code with S256 PKCE, a signed RS256 ID token, and `client_secret_basic`. Register the exact HTTPS callback `https://YOUR-WORKSPACE/api/books/auth/oidc/callback`.

| Setting | Value |
| --- | --- |
| `FINTESSERA_OIDC_ISSUER` | Exact issuer string advertised by the provider |
| `FINTESSERA_OIDC_AUTHORIZATION_URL` | HTTPS authorization endpoint |
| `FINTESSERA_OIDC_TOKEN_URL` | HTTPS token endpoint |
| `FINTESSERA_OIDC_JWKS_URL` | HTTPS JSON Web Key Set endpoint |
| `FINTESSERA_OIDC_REDIRECT_URI` | Registered HTTPS callback |
| `FINTESSERA_OIDC_CLIENT_ID` | Confidential client identifier |
| `FINTESSERA_OIDC_SECRET_FILE` | Path to a protected UTF-8 secret file or mounted secret |
| `FINTESSERA_WEB_ORIGIN` | Public HTTPS workspace origin in the web process |

Set endpoints from the identity provider's discovery document. The service uses the pinned endpoints and rejects redirects. Keep the backend private and publish the HTTPS web interface. The web interface binds a five-minute sign-in attempt to a secure HTTP-only browser cookie. The backend verifies the ID token signature, issuer, audience, expiry and nonce before it issues its own revocable browser session. Provider access tokens are discarded after validation.

Enroll the company member first. Obtain the exact provider subject for the configured client through the authorized identity administration workflow. Bind it explicitly to the member.

```sh
fintessera oidc-binding link WORKSPACE_ID COMPANY_USERNAME PROVIDER_SUBJECT
fintessera oidc-binding revoke WORKSPACE_ID COMPANY_USERNAME PROVIDER_SUBJECT
```

The binding grants only the existing member's roles and company access. Revoking it also invalidates the member's current browser sessions. Local passwords and the synthetic mode remain available. Provider-side account disablement does not automatically revoke already issued FinTessera sessions. Use the local revocation command when removing access.

The synthetic RSA fixture covers signature, issuer, audience, nonce and expiry. A separate Keycloak 26.8.2 test verified a live authorization-code exchange, an enrolled account, refusal of an unlinked account and local session revocation. Deployment-specific integration and independent security review remain open. [Live provider evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/48542286468) · [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html) · [OpenID Connect Discovery](https://openid.net/specs/openid-connect-discovery-1_0.html)
