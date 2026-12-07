"""Collect supported documents from an explicitly selected local folder."""

from hashlib import sha256
from itertools import islice
import os
from pathlib import Path
import stat

import httpx

from .intake import MAX_UPLOAD
from .ledger import LedgerError

MEDIA = {".pdf": ("application/pdf", b"%PDF-"), ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
         ".jpg": ("image/jpeg", b"\xff\xd8\xff"), ".jpeg": ("image/jpeg", b"\xff\xd8\xff")}


def read_document(path, folder, signature):
    if path.is_symlink() or path.is_junction() or path.resolve().parent != folder:
        raise ValueError("Linked documents are excluded")
    initial = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(initial.st_mode) or not 0 < initial.st_size <= MAX_UPLOAD:
        raise ValueError("Choose an ordinary nonempty file of at most 2 MiB")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(initial, opened):
            raise ValueError("The file changed while it was opened")
        content = stream.read(MAX_UPLOAD + 1)
        after = os.fstat(stream.fileno())
    if (not path.resolve().is_relative_to(folder) or opened.st_size != after.st_size
            or opened.st_mtime_ns != after.st_mtime_ns or len(content) > MAX_UPLOAD
            or not content.startswith(signature)):
        raise ValueError("The file changed or its contents do not match a supported document format")
    return content


def collect(client: httpx.Client, directory: Path, limit: int):
    if directory.is_symlink() or directory.is_junction() or not directory.is_dir():
        raise LedgerError("Choose a normal local folder authorized for document collection")
    folder = directory.resolve(strict=True)
    scope = client.get("/workspace")
    scope.raise_for_status()
    workspace = scope.json()
    if workspace["role"] != "preparer":
        raise LedgerError("Local document collection requires a preparer credential", 403)
    files = list(islice(folder.iterdir(), 1001))
    if len(files) > 1000:
        raise LedgerError("Choose a collection folder with at most 1,000 entries")
    results = []
    uploads = 0
    for path in sorted(files, key=lambda item: (item.name.casefold(), item.name)):
        if path.suffix.lower() not in MEDIA:
            continue
        media, signature = MEDIA[path.suffix.lower()]
        item = {"file": path.name}
        try:
            content = read_document(path, folder, signature)
        except (OSError, ValueError) as exc:
            results.append(item | {"status": "invalid_file", "reason": str(exc) if isinstance(exc, ValueError) else "File could not be read"})
            continue
        fingerprint = sha256(content).hexdigest()
        item["sha256"] = fingerprint
        try:
            prior = client.get("/documents/reviews/by-fingerprint", params={"sha256": fingerprint})
            if prior.status_code == 200:
                results.append(item | {"status": "already_collected", "review_id": prior.json()["id"]})
                continue
            if prior.status_code != 404:
                prior.raise_for_status()
            if uploads >= limit:
                results.append(item | {"status": "deferred"})
                continue
            uploads += 1
            response = client.post("/documents/reviews", content=content, headers={"Content-Type": media})
            response.raise_for_status()
            review = response.json()
            if review.get("sha256") != fingerprint:
                raise ValueError("Document review fingerprint does not match")
            results.append(item | {"status": "collected", "review_id": review["id"]})
        except httpx.HTTPStatusError as exc:
            results.append(item | {"status": "request_failed", "http_status": exc.response.status_code})
        except httpx.RequestError:
            results.append(item | {"status": "check_fingerprint_before_resuming"})
        except (ValueError, KeyError, TypeError):
            results.append(item | {"status": "review_response_invalid"})
    return {"workspace": workspace["id"], "files": results}
