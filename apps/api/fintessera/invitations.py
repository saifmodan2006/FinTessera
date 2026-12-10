"""Company-bound enrollment through operator-issued, single-use secrets."""

from secrets import compare_digest, token_urlsafe
from time import time
from typing import Annotated

from pydantic import Field, SecretStr, TypeAdapter, ValidationError
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column

from . import access, ledger
from .models import Base, Identity, Workspace
from .schemas import Input


class Invitation(Base):
    __tablename__ = "company_invitations"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(10))
    __table_args__ = (CheckConstraint("status in ('pending','accepted','revoked')"),)


class Acceptance(Input):
    invitation: Annotated[SecretStr, Field(min_length=43, max_length=43)]
    password: access.Password


def ensure_available(db, tenant, username):
    if (db.get(access.Member, (tenant, username)) is not None
            or db.scalar(select(Identity.name).where(Identity.tenant == tenant, Identity.name == username))):
        raise ledger.LedgerError("An identity already uses that name", 409)


def manage(db, tenant, username, *, role, revoke=False):
    try:
        username = TypeAdapter(access.Username).validate_python(username)
    except ValidationError:
        raise ledger.LedgerError("Use a valid lowercase company username") from None
    if role not in access.MEMBER_ROLES:
        raise ledger.LedgerError("Select a supported company role")
    workspace = db.get(Workspace, tenant)
    if workspace is None or workspace.synthetic:
        raise ledger.LedgerError("Select an existing nonsynthetic workspace", 404)
    revision = ledger.lock_workspace(db, tenant)
    row = db.get(Invitation, (tenant, username))
    operator = access.Principal(tenant, "local-database-operator", "reader", "", "operator", "administrator")
    if revoke:
        if row is None or row.status != "pending":
            raise ledger.LedgerError("No pending invitation exists", 404)
        row.status = "revoked"
        ledger.audit(db, operator, revision, "invitation_revoked", username)
        return {"workspace": tenant, "username": username, "status": row.status}
    ensure_available(db, tenant, username)
    now = int(time())
    if row is not None and row.status == "pending" and row.expires > now:
        raise ledger.LedgerError("Revoke the pending invitation before issuing a replacement", 409)
    token = token_urlsafe(32)
    if row is None:
        row = Invitation(tenant=tenant, username=username)
        db.add(row)
    row.role = role
    row.token_hash = ledger.token_hash(token)
    row.expires = now + 24 * 3600
    row.status = "pending"
    ledger.audit(db, operator, revision, "invitation_issued", username, role=role, expires=row.expires)
    return {"workspace": tenant, "username": username, "invitation": token, "expires": row.expires}


def require_pending(row):
    if row is None or row.status != "pending" or row.expires <= int(time()):
        raise ledger.LedgerError("Invitation is invalid or no longer available", 401)


def accept(db, data, throttle, peer):
    hashed = ledger.token_hash(data.invitation.get_secret_value())
    throttle.take(peer, "invitation", hashed)
    row = db.scalar(select(Invitation).where(Invitation.token_hash == hashed))
    require_pending(row)
    if not access.PASSWORD_CAPACITY.acquire(blocking=False):
        raise ledger.LedgerError("Enrollment is busy. Try again shortly.", 429)
    try:
        verifier = access.encode_password(data.password.get_secret_value())
    finally:
        access.PASSWORD_CAPACITY.release()
    revision = ledger.lock_workspace(db, row.tenant)
    db.refresh(row)
    require_pending(row)
    if not compare_digest(row.token_hash, hashed):
        raise ledger.LedgerError("Invitation is invalid or no longer available", 401)
    ensure_available(db, row.tenant, row.username)
    member = access.Member(tenant=row.tenant, name=row.username, role=row.role, verifier=verifier, enabled=True)
    db.add(member)
    row.status = "accepted"
    ledger.audit(db, member, revision, "invitation_accepted", member.name, role=row.role)
    return {"workspace": member.tenant, "username": member.name, "status": row.status}
