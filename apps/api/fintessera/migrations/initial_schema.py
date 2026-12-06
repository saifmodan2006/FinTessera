from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3))
    synthetic: Mapped[bool]
    revision: Mapped[int] = mapped_column(BigInteger, default=0)


class Identity(Base):
    __tablename__ = "identities"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"))
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(12))
    __table_args__ = (
        UniqueConstraint("tenant", "name"),
        CheckConstraint("role in ('preparer','approver','reader')"),
    )


class Account(Base):
    __tablename__ = "accounts"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(12))
    __table_args__ = (CheckConstraint("kind in ('asset','liability','equity','revenue','expense')"),)


class Period(Base):
    __tablename__ = "periods"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    start: Mapped[date] = mapped_column(Date, primary_key=True)
    end: Mapped[date] = mapped_column(Date)
    locked: Mapped[bool]
    __table_args__ = (CheckConstraint('"end" >= start'),)


class Run(Base):
    __tablename__ = "runs"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source: Mapped[str] = mapped_column(String(160))
    evidence: Mapped[dict] = mapped_column(JSON)
    proposal: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    prepared_by: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    approved_by: Mapped[str | None] = mapped_column(String(80))
    approval_hash: Mapped[str | None] = mapped_column(String(64))
    expires: Mapped[int | None] = mapped_column(BigInteger)
    created: Mapped[int] = mapped_column(BigInteger)
    reversal_of: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        UniqueConstraint("tenant", "source"),
        CheckConstraint("status in ('pending','approved','verified','failed','cancelled')"),
        Index("ix_runs_tenant_status", "tenant", "status"),
    )


class Journal(Base):
    __tablename__ = "journals"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36))
    source: Mapped[str] = mapped_column(String(160))
    booked: Mapped[date] = mapped_column(Date)
    memo: Mapped[str] = mapped_column(String(160))
    currency: Mapped[str] = mapped_column(String(3))
    reversal_of: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "run_id"], ["runs.tenant", "runs.id"]),
        ForeignKeyConstraint(["tenant", "reversal_of"], ["journals.tenant", "journals.id"]),
        UniqueConstraint("tenant", "source"), UniqueConstraint("tenant", "run_id"),
        UniqueConstraint("tenant", "reversal_of"),
        Index("ix_journal_tenant_booked", "tenant", "booked"),
    )


class Line(Base):
    __tablename__ = "lines"
    tenant: Mapped[str] = mapped_column(String(40), primary_key=True)
    journal_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    account: Mapped[str] = mapped_column(String(20))
    debit: Mapped[int] = mapped_column(BigInteger)
    credit: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "journal_id"], ["journals.tenant", "journals.id"]),
        ForeignKeyConstraint(["tenant", "account"], ["accounts.tenant", "accounts.code"]),
        CheckConstraint("(debit > 0 and credit = 0) or (credit > 0 and debit = 0)"),
        Index("ix_line_tenant_account", "tenant", "account"),
    )


class BankRow(Base):
    __tablename__ = "bank_rows"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), primary_key=True)
    booked: Mapped[date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(BigInteger)
    memo: Mapped[str] = mapped_column(String(160))
    provenance: Mapped[str] = mapped_column(String(64))
    matched_journal: Mapped[str | None] = mapped_column(String(36))
    __table_args__ = (
        ForeignKeyConstraint(["tenant", "matched_journal"], ["journals.tenant", "journals.id"]),
        UniqueConstraint("tenant", "matched_journal"),
        CheckConstraint("amount != 0"),
    )


class Event(Base):
    __tablename__ = "audit_events"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    action: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(160))
    occurred: Mapped[int] = mapped_column(BigInteger)
    detail: Mapped[dict] = mapped_column(JSON)
