"""Document parsing endpoint for a filesystem-local Unix socket."""

import os
from pathlib import Path
import stat

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
import uvicorn

from .intake import MAX_UPLOAD, MEDIA, run_worker
from .ledger import LedgerError
from .spreadsheet import MEDIA as WORKBOOK_MEDIA, SCHEMAS as WORKBOOK_SCHEMAS

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
KINDS = MEDIA | {"fintessera-invoice-metadata", WORKBOOK_MEDIA} | set(WORKBOOK_SCHEMAS)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract")
async def parse(request: Request):
    media = request.headers.get("content-type", "")
    if media not in KINDS:
        return JSONResponse({"detail": "Unsupported document type"}, status_code=415)
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_UPLOAD:
            return JSONResponse({"detail": "Document exceeds 2 MiB"}, status_code=413)
        content.extend(chunk)
    try:
        return await run_in_threadpool(run_worker, bytes(content), media, local=True)
    except LedgerError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)


def main():
    socket_path = Path(os.environ.get("FINTESSERA_PARSER_SOCKET", "/parser/worker.sock"))
    if socket_path.exists():
        if socket_path.is_symlink() or not stat.S_ISSOCK(socket_path.stat().st_mode):
            raise RuntimeError("The configured parser endpoint must be a Unix socket")
        socket_path.unlink()
    uvicorn.run(app, uds=str(socket_path), access_log=False, limit_concurrency=8,
                timeout_keep_alive=2)


if __name__ == "__main__":
    main()
