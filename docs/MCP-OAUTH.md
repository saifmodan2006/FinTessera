# Remote MCP over HTTPS

FinTessera can run a separate OAuth-protected Streamable HTTP process. It serves the read-only tool catalog. Stdio, the synthetic demo and managed loopback HTTP keep their existing behavior.

Before opening the remote process, configure a compatible OAuth 2.1 authorization server. Register the canonical MCP HTTPS URL as a resource and grant `fintessera:read` only to intended users. The provider must expose authorization server metadata or OpenID Connect discovery. It must support authorization requests with a resource indicator and give the MCP resource server a dedicated confidential token introspection client.

| Setting | Value |
| --- | --- |
| `FINTESSERA_MCP_REMOTE_URL` | Canonical HTTPS resource ending in `/mcp` |
| `FINTESSERA_OIDC_ISSUER` | Exact provider issuer matching company subject bindings |
| `FINTESSERA_MCP_INTROSPECTION_URL` | Pinned HTTPS RFC 7662 introspection endpoint |
| `FINTESSERA_MCP_INTROSPECTION_ID` | Introspection client ID |
| `FINTESSERA_MCP_INTROSPECTION_SECRET_FILE` | Protected file containing the introspection secret |

Use the existing OIDC binding command to associate the provider's access-token subject with an enrolled company member. Configure the provider to return the same stable subject for the approved mapping. Remote requests resolve to that member's company. Browser portfolio grants do not extend the remote token's access. The service introspects every request and requires an active bearer token with the exact resource audience, issuer, expiry, subject and read scope. The database member must still be enabled.

```sh
fintessera mcp-remote --host 127.0.0.1 --port 8090 --certfile /path/to/certificate.pem --keyfile /path/to/private-key.pem
```

No existing startup command enables this process. Run database migrations through the application before starting it. If a gateway forwards traffic, preserve the canonical host and use TLS to the process. Native clients may omit `Origin`. Requests with an origin must use the resource's HTTPS origin. The server provides RFC 9728 discovery at `/.well-known/oauth-protected-resource/mcp` and sends Bearer challenges for authentication errors. Authentication logs record outcomes only. Rate limits apply per connecting peer and to the process as a whole. Apply deployment-specific rate limits at the public edge.

The official Python MCP SDK and MCP Inspector 2.18.0 tested live TLS reads using tokens issued by a disposable Keycloak 26.8.2 realm. The Python SDK tested concurrent sessions in two organizations. For that provider, the introspection client ID matches the exact MCP resource audience and the read scope maps the stable user subject into introspection. The smoke passes preissued provider tokens to clients. Automatic OAuth onboarding across client applications and independent security review remain open. [Live provider evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/48542286468) · [MCP authorization specification](https://modelcontextprotocol.io/specification/latest/basic/authorization) · [Token introspection](https://www.rfc-editor.org/rfc/rfc7662.html)
