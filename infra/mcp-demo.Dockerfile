ARG BASE_IMAGE
FROM ${BASE_IMAGE}
LABEL io.modelcontextprotocol.server.name="io.github.saifmodan2006/fintessera"
COPY --chmod=0555 infra/mcp-demo.sh /usr/local/bin/fintessera-mcp-demo
ENTRYPOINT ["/usr/local/bin/fintessera-mcp-demo"]
CMD []
