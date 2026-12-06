# Local Streamable HTTP

Use `fintessera mcp-http --port 8089` with an initialized workspace database. Connect an MCP client to `http://127.0.0.1:8089/mcp` and configure its Authorization header with a managed read-scoped API credential. Issue this credential using the existing `fintessera member api WORKSPACE USER` command. Use the client's secret storage and keep credentials out of source files.

The transport implements the Streamable HTTP behavior of the pinned Python SDK and its 2025-11-25 protocol revision. It binds to loopback, authenticates each request, checks Host and Origin, limits request bodies to 128 KiB, and returns JSON responses. The server holds no protocol session state. It excludes the draft tool and requires a managed reader credential. It rejects browser credentials, demo tokens, draft credentials and revoked tokens. Stdio remains available with its existing credential behavior.

The local endpoint uses a workspace bearer credential and supports clients that accept an explicit Authorization header. OAuth discovery, public TLS hosting and the newer 2026-07-28 protocol revision require separate integration and verification. [Streamable HTTP specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
