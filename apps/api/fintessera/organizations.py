"""Operator-provisioned organizations and explicit read-only company grants."""

from dataclasses import replace
from typing import Annotated
from uuid import uuid4

from pydantic import Field
from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, mapped_column

from . import access, ledger
from .models import Base, Event, Workspace
from .schemas import Input


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    timezone: Mapped[str] = mapped_column(String(64), server_default="UTC")


class Company(Base):
    __tablename__ = "organization_companies"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    organization: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    __table_args__ = (UniqueConstraint("tenant", "organization"),)


class ReadGrant(Base):
    __tablename__ = "portfolio_read_grants"
    home: Mapped[str] = mapped_column(String(40), primary_key=True)
    member: Mapped[str] = mapped_column(String(64), primary_key=True)
    company: Mapped[str] = mapped_column(String(40), primary_key=True)
    organization: Mapped[str] = mapped_column(String(40))
    __table_args__ = (
        ForeignKeyConstraint(["home", "member"], ["members.tenant", "members.name"]),
        ForeignKeyConstraint(["home", "organization"], ["organization_companies.tenant", "organization_companies.organization"]),
        ForeignKeyConstraint(["company", "organization"], ["organization_companies.tenant", "organization_companies.organization"]),
        CheckConstraint("home <> company"),
    )


class Administrator(Base):
    __tablename__ = "organization_administrators"
    home: Mapped[str] = mapped_column(String(40), primary_key=True)
    member: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization: Mapped[str] = mapped_column(String(40))
    __table_args__ = (
        ForeignKeyConstraint(["home", "member"], ["members.tenant", "members.name"]),
        ForeignKeyConstraint(["home", "organization"], ["organization_companies.tenant", "organization_companies.organization"]),
    )


class CompanyGrant(Input):
    home: Annotated[str, Field(min_length=1, max_length=40)]
    company: Annotated[str, Field(min_length=1, max_length=40)]
    username: access.Username
    enabled: bool


def create(db, name, *, identifier=None):
    if not 1 <= len(name.strip()) <= 120:
        raise ledger.LedgerError("Provide an organization name of one to 120 characters")
    row = Organization(id=identifier or str(uuid4()), name=name.strip())
    db.add(row)
    db.flush()
    return row


def require_organization(db, identifier):
    row = db.get(Organization, identifier)
    if row is None:
        raise ledger.LedgerError("Organization not found", 404)
    return row


def configure_timezone(db, identifier, zone):
    from .accounting_calendar import timezone

    timezone(zone)
    changed = db.execute(update(Organization).where(Organization.id == identifier)
                         .values(timezone=zone).returning(Organization.id)).scalar_one_or_none()
    if changed is None:
        raise ledger.LedgerError("Organization not found", 404)
    return {"organization": identifier, "timezone": zone}


def change_read_grant(db, home, username, company, *, enable, actor=None):
    authorized = require_administrator(db, actor) if actor is not None else None
    source = db.get(Company, home)
    target = db.get(Company, company)
    if (source is None or target is None or company == home or target.organization != source.organization
            or (authorized is not None and authorized != source.organization)):
        raise ledger.LedgerError("Select two companies in the same organization", 404)
    if actor is not None and (actor.tenant, actor.name) == (home, username):
        raise ledger.LedgerError("Another authorized administrator must manage your own company access", 403)
    # All grant changes lock company rows in the same order. Enrollment and
    # revocation of the originating identity use the same home lock.
    tenants = {home, company}
    if actor is not None:
        tenants.add(actor.tenant)
    revisions = {tenant: ledger.lock_workspace(db, tenant) for tenant in sorted(tenants)}
    if actor is not None:
        require_administrator(db, actor, refresh=True)
    member = db.get(access.Member, (home, username))
    if member is None or (enable and not member.enabled):
        raise ledger.LedgerError("Select an existing enabled home-company member", 404)
    existing = db.get(ReadGrant, (home, username, company))
    if enable and existing is None:
        db.add(ReadGrant(home=home, member=username, company=company, organization=source.organization))
    elif not enable and existing is not None:
        db.delete(existing)
    else:
        raise ledger.LedgerError("This company grant is already in the requested state", 409)
    operator = (access.Principal(company, "local-database-operator", "reader", "", "operator", "administrator")
                if actor is None else replace(actor, tenant=company))
    ledger.audit(db, operator, revisions[company], "company_read_granted" if enable else "company_read_revoked",
                 username, home=home, organization=source.organization, administrator_home=actor.tenant if actor else None)
    return {"organization": source.organization, "home": home, "company": company,
            "username": username, "read_granted": enable}


def portfolio(db, actor):
    require_browser(actor)
    home = db.get(Workspace, actor.tenant)
    company = db.get(Company, actor.tenant)
    if company is None:
        return {"organization": None, "home": home.id, "companies": [company_summary(home, actor.role)]}
    organization = db.get(Organization, company.organization)
    other_companies = db.scalars(
        select(Workspace).join(ReadGrant, ReadGrant.company == Workspace.id)
        .where(ReadGrant.home == home.id, ReadGrant.member == actor.name,
               ReadGrant.organization == organization.id).order_by(Workspace.name, Workspace.id)
    )
    delegated = db.get(Administrator, (actor.tenant, actor.name))
    return {"organization": {"id": organization.id, "name": organization.name}, "home": home.id,
            "companies": [company_summary(home, actor.role),
                          *(company_summary(row, "reader") for row in other_companies)],
            **({"can_manage": True} if delegated and actor.member_role == "administrator" else {})}


def company_summary(workspace, role):
    return {"id": workspace.id, "name": workspace.name, "role": role}


def require_browser(actor):
    if not isinstance(actor, access.Principal) or actor.kind != "browser":
        raise ledger.LedgerError("A home-company browser session is required", 403)


def require_administrator(db, actor, *, refresh=False):
    require_browser(actor)
    row = db.get(Administrator, (actor.tenant, actor.name), populate_existing=refresh)
    member = db.get(access.Member, (actor.tenant, actor.name), populate_existing=refresh)
    if row is None or member is None or not member.enabled or member.role != "administrator":
        raise ledger.LedgerError("This session has no delegated organization administration", 403)
    if refresh and access.session_principal(db, actor.token_hash, refresh=True) is None:
        raise ledger.LedgerError("The administrator session is no longer authorized", 403)
    return row.organization


def delegate(db, home, username, *, enable):
    company = db.get(Company, home)
    if company is None:
        raise ledger.LedgerError("Select a managed company in an organization", 404)
    revision = ledger.lock_workspace(db, home)
    member = db.get(access.Member, (home, username))
    if member is None or (enable and (not member.enabled or member.role != "administrator")):
        raise ledger.LedgerError("Select an enabled company administrator", 404)
    delegated = db.get(Administrator, (home, username))
    if enable and delegated is None:
        db.add(Administrator(home=home, member=username, organization=company.organization))
    elif not enable and delegated is not None:
        db.delete(delegated)
    else:
        raise ledger.LedgerError("Delegation is already in the requested state", 409)
    operator = access.Principal(home, "local-database-operator", "reader", "", "operator", "administrator")
    ledger.audit(db, operator, revision, "organization_admin_granted" if enable else "organization_admin_revoked",
                 username, organization=company.organization)
    return {"organization": company.organization, "workspace": home, "username": username, "delegated": enable}


def directory(db, actor):
    organization = require_administrator(db, actor)
    company_query = select(Workspace.id, Workspace.name).join(Company, Company.tenant == Workspace.id).where(
        Company.organization == organization).order_by(Workspace.name, Workspace.id)
    companies = [{"id": identifier, "name": name} for identifier, name in db.execute(company_query.limit(200))]
    member_query = select(access.Member.tenant, access.Member.name).join(
        Company, Company.tenant == access.Member.tenant).where(
        Company.organization == organization, access.Member.enabled.is_(True)
    ).order_by(access.Member.tenant, access.Member.name)
    members = [{"home": tenant, "username": name} for tenant, name in db.execute(member_query.limit(400))]
    grants = [{"home": row.home, "company": row.company, "username": row.member}
              for row in db.scalars(select(ReadGrant).where(ReadGrant.organization == organization)
                                    .order_by(ReadGrant.home, ReadGrant.member, ReadGrant.company).limit(400))]
    return {"organization": organization, "companies": companies, "members": members, "grants": grants,
            "history": history(db, organization)}


def select_company(db, actor, company, method):
    require_browser(actor)
    if method != "GET" or not 1 <= len(company) <= 40:
        raise ledger.LedgerError("Portfolio access is available for company reads", 403)
    grant = db.get(ReadGrant, (actor.tenant, actor.name, company))
    if grant is None:
        raise ledger.LedgerError("Company is unavailable to this session", 404)
    # Use a reserved name so owner-specific GET operations never confuse a
    # portfolio reader with an unrelated company member with the same name.
    return replace(actor, tenant=company, name="portfolio:" + actor.name, role="reader",
                   kind="portfolio", member_role="reviewer", scope="read")


def history(db, identifier):
    require_organization(db, identifier)
    events = db.scalars(
        select(Event).join(Company, Event.tenant == Company.tenant).where(
            Company.organization == identifier,
            Event.action.in_(("company_onboarded", "company_read_granted", "company_read_revoked",
                              "organization_admin_granted", "organization_admin_revoked"))
        ).order_by(Event.occurred.desc(), Event.tenant, Event.revision.desc()).limit(100)
    )
    return [{"company": row.tenant, "action": row.action, "subject": row.subject, "occurred": row.occurred,
             "actor": row.actor, "details": row.detail} for row in events]
