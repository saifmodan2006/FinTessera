"""Import explicitly picked Drive files with short-lived per-file OAuth access."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
from time import time
from typing import Annotated

import httpx
from pydantic import Field, SecretStr
from sqlalchemy import BigInteger, ForeignKeyConstraint, String, select
from sqlalchemy.orm import Mapped, mapped_column

from . import intake, ledger
from .models import Base
from .schemas import Input


FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
API_ROOT = "https://www.googleapis.com/drive/v3/files/"
TOKEN_INFO = "https://oauth2.googleapis.com/tokeninfo"
FILE_ID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,120}$")]
SIGNATURES = {"application/pdf": b"%PDF-", "image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n"}


class DriveImport(Base):
    __tablename__ = "drive_document_imports"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    file_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    version: Mapped[str] = mapped_column(String(20), primary_key=True)
    review_id: Mapped[str] = mapped_column(String(36))
    sha256: Mapped[str] = mapped_column(String(64))
    modified: Mapped[str] = mapped_column(String(40))
    imported_at: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (ForeignKeyConstraint(["tenant", "review_id"], ["document_reviews.tenant", "document_reviews.id"]),)


class PickedFile(Input):
    access_token: Annotated[SecretStr, Field(min_length=10, max_length=4096)]
    file_id: FILE_ID


def picker_config():
    config = {"client_id": os.environ.get("FINTESSERA_DRIVE_CLIENT_ID"),
              "api_key": os.environ.get("FINTESSERA_DRIVE_PICKER_KEY"),
              "project_number": os.environ.get("FINTESSERA_DRIVE_PROJECT_NUMBER")}
    return config if all(config.values()) else None


def oauth_client():
    return httpx.Client(timeout=8, follow_redirects=False, trust_env=False)


def fetch(client, url, *, params=None, headers=None, form=None, byte_limit=8192):
    for attempt in range(2):
        try:
            with client.stream("POST" if form else "GET", url, params=params, headers=headers, data=form) as response:
                status = response.status_code
                if status == 200:
                    content = bytearray()
                    for chunk in response.iter_bytes(65536):
                        if len(content) + len(chunk) > byte_limit:
                            raise ledger.LedgerError("Drive response exceeds the supported size", 413)
                        content.extend(chunk)
                    return bytes(content)
                if status in (400, 401):
                    raise ledger.LedgerError("Google Drive authorization expired or was rejected", 401)
                if status in (403, 404):
                    raise ledger.LedgerError("Google Drive did not authorize this selected file", 403)
                if status not in (429, 500, 502, 503, 504):
                    break
        except httpx.TransportError:
            if attempt:
                break
    raise ledger.LedgerError("Google Drive is temporarily unavailable. Retry the selected file.", 503)


def decode(content):
    try:
        value = json.loads(content)
    except (ValueError, RecursionError) as error:
        raise ledger.LedgerError("Google Drive returned invalid metadata", 502) from error
    if not isinstance(value, dict):
        raise ledger.LedgerError("Google Drive returned invalid metadata", 502)
    return value


def authorized(client, token, expected_client):
    value = decode(fetch(client, TOKEN_INFO, form={"access_token": token}))
    if value.get("aud", value.get("audience")) != expected_client:
        raise ledger.LedgerError("Use authorization issued to this FinTessera Drive client", 403)
    lifetime = str(value.get("expires_in", ""))
    if not re.fullmatch(r"[0-9]{1,8}", lifetime) or int(lifetime) <= 0:
        raise ledger.LedgerError("Google Drive authorization expired", 401)
    scope = value.get("scope")
    if not isinstance(scope, str) or set(scope.split()) != {FILE_SCOPE}:
        raise ledger.LedgerError("Grant only the selected-file Google Drive scope", 403)


def metadata(client, file_id, headers):
    value = decode(fetch(client, API_ROOT + file_id, headers=headers, params={
        "fields": "id,version,modifiedTime,mimeType,size,trashed,capabilities(canDownload)",
    }))
    version, size, media, modified = (value.get(key) for key in ("version", "size", "mimeType", "modifiedTime"))
    capabilities = value.get("capabilities")
    if (value.get("id") != file_id or value.get("trashed") is not False
            or not isinstance(capabilities, dict) or capabilities.get("canDownload") is not True):
        raise ledger.LedgerError("The selected Google Drive file is unavailable for download", 403)
    if not isinstance(media, str) or media not in intake.MEDIA:
        raise ledger.LedgerError("Select a PDF, PNG, or JPEG file in Google Drive", 415)
    if not isinstance(size, str) or not re.fullmatch(r"[1-9][0-9]{0,10}", size) or int(size) > intake.MAX_UPLOAD:
        raise ledger.LedgerError("The selected Google Drive file must be at most 2 MiB", 413)
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,20}", version):
        raise ledger.LedgerError("Google Drive returned an invalid file version", 502)
    try:
        if not isinstance(modified, str) or len(modified) > 40 or datetime.fromisoformat(modified).tzinfo != timezone.utc:
            raise ValueError("invalid UTC date")
    except ValueError as error:
        raise ledger.LedgerError("Google Drive returned an invalid modification date", 502) from error
    return version, int(size), media, modified


def info(item):
    return {"file_id": item.file_id, "version": item.version, "review_id": item.review_id,
            "sha256": item.sha256, "modified": item.modified, "imported_at": item.imported_at}


def history(db, tenant):
    rows = db.scalars(select(DriveImport).where(DriveImport.tenant == tenant)
                      .order_by(DriveImport.imported_at.desc(), DriveImport.file_id, DriveImport.version).limit(100))
    return [info(item) for item in rows]


def collect(db, actor, selected):
    ledger.require(actor, "preparer")
    expected_client = os.environ.get("FINTESSERA_DRIVE_CLIENT_ID")
    if not expected_client:
        raise ledger.LedgerError("Google Drive collection is unavailable until the operator configures its OAuth client", 503)
    token = selected.access_token.get_secret_value()
    headers = {"Authorization": "Bearer " + token}
    with oauth_client() as client:
        authorized(client, token, expected_client)
        observed = metadata(client, selected.file_id, headers)
        version, size, media, modified = observed
        key = (actor.tenant, selected.file_id, version)
        existing = db.get(DriveImport, key)
        if existing is not None:
            return {**info(existing), "status": "unchanged"}
        raw = fetch(client, API_ROOT + selected.file_id, headers=headers, params={"alt": "media"}, byte_limit=size)
        if len(raw) != size or not raw.startswith(SIGNATURES[media]):
            raise ledger.LedgerError("Google Drive media does not match its declared size or type", 415)
        if metadata(client, selected.file_id, headers) != observed:
            raise ledger.LedgerError("The Google Drive file changed during import. Retry the selected file.", 409)
    review = intake.receive(db, actor, raw, media)
    revision = ledger.lock_workspace(db, actor.tenant)
    existing = db.get(DriveImport, key)
    if existing is not None:
        return {**info(existing), "status": "unchanged"}
    item = DriveImport(tenant=actor.tenant, file_id=selected.file_id, version=version,
                       review_id=review["id"], sha256=sha256(raw).hexdigest(), modified=modified, imported_at=int(time()))
    db.add(item)
    ledger.audit(db, actor, revision, "drive_document_collected", review["id"], file_id=item.file_id,
                 version=version, sha256=item.sha256)
    return {**info(item), "status": "imported"}

