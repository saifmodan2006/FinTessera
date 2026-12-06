#!/bin/sh
set -eu
workspace=$(mktemp -d /tmp/fintessera-demo.XXXXXXXX)
export FINTESSERA_DATABASE_URL="sqlite:///$workspace/books.db"
export FINTESSERA_TOKEN=ledger-reader
export FINTESSERA_MCP_ALLOW_DRAFTS=0
fintessera demo >&2
exec fintessera mcp
