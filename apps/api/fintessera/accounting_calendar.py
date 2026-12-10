"""Resolve dated workflow windows using the company's accounting calendar."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import model_validator
from sqlalchemy import Date, ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column

from . import access, ledger, organizations
from .models import Base, Period, Workspace
from .schemas import Input, PostingDate


class CompanyCalendar(Base):
    __tablename__ = "company_calendars"
    tenant: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    timezone: Mapped[str | None] = mapped_column(String(64))
    report_start: Mapped[date | None] = mapped_column(Date)
    report_end: Mapped[date | None] = mapped_column(Date)


class PeriodOptions(Input):
    mode: Literal["previous_month", "current_month", "previous_fiscal_period", "reporting_period", "custom_range"]
    start: PostingDate | None = None
    end: PostingDate | None = None

    @model_validator(mode="after")
    def explicit_range(self):
        if self.mode == "custom_range":
            if not valid_range(self.start, self.end):
                raise ValueError("Select a valid date range of up to 366 days")
        elif self.start is not None or self.end is not None:
            raise ValueError("Dates apply only to the custom range")
        return self


def valid_range(start, end):
    return start is not None and end is not None and date.min < start <= end and (end - start).days <= 365


def timezone(name):
    try:
        if not 1 <= len(name) <= 64:
            raise ValueError
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ledger.LedgerError("Use an IANA timezone such as Asia/Kolkata or UTC") from None


def configure_company(db, tenant, zone, start, end):
    if db.get(Workspace, tenant) is None:
        raise ledger.LedgerError("Company not found", 404)
    if zone:
        timezone(zone)
    if (start is not None or end is not None) and not valid_range(start, end):
        raise ledger.LedgerError("Provide both reporting dates and a range of up to 366 days")
    revision = ledger.lock_workspace(db, tenant)
    row = db.get(CompanyCalendar, tenant)
    if row is None:
        row = CompanyCalendar(tenant=tenant)
        db.add(row)
    row.timezone, row.report_start, row.report_end = zone, start, end
    operator = access.Principal(tenant, "local-database-operator", "reader", "", "operator", "administrator")
    ledger.audit(db, operator, revision, "company_calendar_set", tenant, timezone=zone,
                 start=start.isoformat() if start else None, end=end.isoformat() if end else None)
    return {"workspace": tenant, "timezone": zone, "report_start": start.isoformat() if start else None,
            "report_end": end.isoformat() if end else None}


def resolve(db, tenant, options, now):
    calendar = db.get(CompanyCalendar, tenant)
    company = db.get(organizations.Company, tenant)
    organization = db.get(organizations.Organization, company.organization) if company else None
    zone = (calendar.timezone if calendar else None) or (organization.timezone if organization else "UTC")
    local_day = datetime.fromtimestamp(now, timezone(zone)).date()
    if options.mode == "custom_range":
        start, end = options.start, options.end
    elif options.mode == "reporting_period":
        start, end = (calendar.report_start, calendar.report_end) if calendar else (None, None)
    elif options.mode == "previous_fiscal_period":
        fiscal = db.scalar(select(Period).where(Period.tenant == tenant, Period.end < local_day)
                           .order_by(Period.end.desc(), Period.start.desc()).limit(1))
        start, end = (fiscal.start, fiscal.end) if fiscal else (None, None)
    else:
        start = local_day.replace(day=1)
        if options.mode == "previous_month":
            end = start - timedelta(days=1)
            start = end.replace(day=1)
        else:
            end = start.replace(day=monthrange(start.year, start.month)[1])
    if not valid_range(start, end):
        raise ledger.LedgerError("The selected accounting window is unavailable or exceeds 366 days", 409)
    return {"period_start": start.isoformat(), "period_end": end.isoformat(), "timezone": zone}
