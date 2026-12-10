"""Operator-enrolled members and revocable, role-bound credentials."""

from dataclasses import dataclass
from hashlib import scrypt
from secrets import compare_digest, token_bytes, token_urlsafe
from threading import BoundedSemaphore, Lock
from time import monotonic, time
from typing import Annotated, Literal

from pydantic import Field, SecretStr
from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint, String, select, update
from sqlalchemy.orm import Mapped, mapped_column

from . import ledger
from .models import Base, Identity, Workspace
from .schemas import Input

SESSION_LIFETIME = 8 * 3600
MEMBER_ROLES = ("accountant", "approver", "reviewer", "administrator", "developer")
ROLE_MAP = {"accountant": "preparer", "approver": "approver", "reviewer": "reader",
            "administrator": "reader", "developer": "reader"}
Username = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{1,63}$")]
Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]
CredentialKind = Literal["browser", "api"]
PASSWORD_CAPACITY = BoundedSemaphore(2)


class Member(Base):
    __tablename__ = "members"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    verifier: Mapped[str] = mapped_column(String(160))
    enabled: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (CheckConstraint("role in ('accountant','approver','reviewer','administrator','developer')"),)


class AccessSession(Base):
    __tablename__ = "access_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant: Mapped[str] = mapped_column(String(40))
    member: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(8))
    expires: Mapped[int] = mapped_column(BigInteger, index=True)
    revoked_at: Mapped[int | None] = mapped_column(BigInteger)
    scope: Mapped[str] = mapped_column(String(20), default="read")
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "member"], ["members.tenant", "members.name"]),
        CheckConstraint("kind in ('browser','api')"),
    )


@dataclass(frozen=True)
class Principal:
    tenant: str
    name: str
    role: str
    token_hash: str
    kind: str
    member_role: str
    scope: str = "read"


class Login(Input):
    workspace: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")]
    username: Username
    password: Password


class AccountInput(Input):
    username: Username
    password: Password


class LoginThrottle:
    def __init__(self):
        self.mutex = Lock()
        self.keys = {}
        self.limit = 8
        self.window = 60

    def take(self, peer, workspace, username):
        now = monotonic()
        key = ledger.digest([peer, workspace, username])
        peer_key = ledger.digest(["peer", peer])
        with self.mutex:
            self.keys = {item: value for item, value in self.keys.items() if value[0] > now}
            if len(self.keys) >= 2048 and key not in self.keys:
                raise ledger.LedgerError("Sign-in is busy. Try again shortly.", 429)
            for bucket, maximum in ((key, self.limit), (peer_key, 120)):
                until, attempts = self.keys.get(bucket, (now + self.window, 0))
                if attempts >= maximum:
                    raise ledger.LedgerError("Too many sign-in attempts. Try again shortly.", 429)
                self.keys[bucket] = (until, attempts + 1)


def derive(password, salt):
    return scrypt(password.encode("utf-8"), salt=salt, n=2**17, r=8, p=1,
                  dklen=32, maxmem=160 * 1024 * 1024).hex()


def encode_password(password):
    salt = token_bytes(16)
    return f"scrypt-17:{salt.hex()}:{derive(password, salt)}"


def verify_password(password, stored):
    # Unknown members still incur the same derivation cost as existing members.
    _, salt, expected = (stored or f"scrypt-17:{'00' * 16}:{'00' * 32}").split(":")
    return compare_digest(derive(password, bytes.fromhex(salt)), expected)


def login(db, data, throttle, peer):
    throttle.take(peer, data.workspace, data.username)
    if not PASSWORD_CAPACITY.acquire(blocking=False):
        raise ledger.LedgerError("Sign-in is busy. Try again shortly.", 429)
    try:
        member = db.get(Member, (data.workspace, data.username))
        verifier = member.verifier if member is not None else None
        valid = verify_password(data.password.get_secret_value(), verifier)
    finally:
        PASSWORD_CAPACITY.release()
    if not valid or member is None or not member.enabled:
        raise ledger.LedgerError("Invalid workspace, username or password", 401)
    revision = ledger.lock_workspace(db, data.workspace)
    # Recheck after locking so a simultaneous reset cannot issue an old-password session.
    db.refresh(member)
    if not member.enabled or not compare_digest(member.verifier, verifier):
        raise ledger.LedgerError("Invalid workspace, username or password", 401)
    return issue(db, member, "browser", SESSION_LIFETIME, revision)


def issue(db, member, kind: CredentialKind, ttl, revision, scope="read"):
    secret = token_urlsafe(32)
    expiry = int(time()) + ttl
    db.add(AccessSession(token_hash=ledger.token_hash(secret), tenant=member.tenant,
                         member=member.name, kind=kind, expires=expiry, revoked_at=None, scope=scope))
    ledger.audit(db, member, revision, "access_issued", member.name, credential=kind, expires=expiry, scope=scope)
    return {"token": secret, "expires": expiry, "kind": kind, "scope": scope}


def session_principal(db, hashed, *, api_only=False, refresh=False):
    row = db.get(AccessSession, hashed, populate_existing=refresh)
    if row is None or row.revoked_at is not None or row.expires <= int(time()) or (api_only and row.kind != "api"):
        return None
    member = db.get(Member, (row.tenant, row.member), populate_existing=refresh)
    if member is None or not member.enabled:
        return None
    if row.kind == "api":
        role = "preparer" if row.scope == "journal:draft" and member.role == "accountant" else "reader"
    else:
        role = ROLE_MAP[member.role]
    return Principal(row.tenant, row.member, role, hashed, row.kind, member.role, row.scope)


def revoke(db, actor):
    revision = ledger.lock_workspace(db, actor.tenant)
    row = db.get(AccessSession, actor.token_hash)
    if row is None or row.kind != "browser":
        raise ledger.LedgerError("A browser session is required", 403)
    row.revoked_at = int(time())
    ledger.audit(db, actor, revision, "access_revoked", actor.name, credential="browser")


def administer(db, workspace, username, *, operation, account=None, role=None, days=30):
    ws = db.get(Workspace, workspace)
    if ws is None or ws.synthetic:
        raise ledger.LedgerError("Select an existing nonsynthetic workspace", 404)
    revision = ledger.lock_workspace(db, workspace)
    member = db.get(Member, (workspace, username))
    if operation == "enroll":
        collision = db.scalar(select(Identity).where(Identity.tenant == workspace, Identity.name == username))
        if member or collision:
            raise ledger.LedgerError("An identity already uses that name", 409)
        member = Member(tenant=workspace, name=username, role=role,
                        verifier=encode_password(account.password.get_secret_value()), enabled=True)
        db.add(member)
    else:
        if member is None:
            raise ledger.LedgerError("Member not found", 404)
        if operation in ("api", "draft-api"):
            if operation == "draft-api" and member.role != "accountant":
                raise ledger.LedgerError("Draft credentials require an accountant identity", 403)
            if not member.enabled or not 1 <= days <= 90:
                raise ledger.LedgerError("Use an enabled member and an expiry of one to 90 days")
            scope = "journal:draft" if operation == "draft-api" else "read"
            return issue(db, member, "api", days * 86400, revision, scope)
        if operation == "reset":
            member.verifier = encode_password(account.password.get_secret_value())
        elif operation == "disable":
            member.enabled = False
        elif operation != "revoke":
            raise ledger.LedgerError("Unsupported member operation")
        db.execute(update(AccessSession).where(AccessSession.tenant == workspace, AccessSession.member == username,
                                              AccessSession.revoked_at.is_(None)).values(revoked_at=int(time())))
    operator = Principal(workspace, "local-database-operator", "reader", "", "operator", "administrator")
    ledger.audit(db, operator, revision, f"member_{operation}", username)
    return {"workspace": workspace, "username": username, "role": member.role, "enabled": member.enabled}
