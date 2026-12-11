"""Read firm task counts only for companies in the user's authorized portfolio."""

from sqlalchemy import case, func, select

from . import accounting_cases, organizations, scheduler, workflows


def summary(db, actor, as_of):
    portfolio = organizations.portfolio(db, actor)
    companies = portfolio["companies"][:50]
    scope = [company["id"] for company in companies]
    finding = accounting_cases.Case
    cases = db.execute(select(
        finding.tenant, func.count().label("open_cases"),
        func.sum(case((finding.severity.in_(("high", "critical")), 1), else_=0)).label("priority_cases"),
        func.sum(case((finding.state == "awaiting_review", 1), else_=0)).label("case_reviews"),
        func.sum(case((finding.due < as_of, 1), else_=0)).label("overdue_cases"),
        func.sum(case((finding.category == "missing_document", 1), else_=0)).label("missing_documents"),
    ).where(finding.tenant.in_(scope), finding.state != "resolved").group_by(finding.tenant)).mappings()
    counts = {row["tenant"]: {key: int(value) for key, value in row.items() if key != "tenant"} for row in cases}

    run = workflows.WorkflowRun
    reviews = dict(db.execute(select(run.tenant, func.count()).where(
        run.tenant.in_(scope), run.status == "awaiting_review", run.results[0]["kind"].as_string() == "month_end_packet",
        run.results[0]["result"]["period_end"].as_string() <= as_of.isoformat(),
    ).group_by(run.tenant)).tuples().all())

    schedule = scheduler.Schedule
    exceptions = dict(db.execute(select(schedule.tenant, func.count()).where(
        schedule.tenant.in_(scope), schedule.enabled.is_(True), schedule.last_exception.is_not(None),
    ).group_by(schedule.tenant)).tuples().all())

    empty = dict(open_cases=0, priority_cases=0, case_reviews=0, overdue_cases=0, missing_documents=0)
    return {"as_of": as_of.isoformat(), "truncated": len(portfolio["companies"]) > len(companies),
            "companies": [{**company, **counts.get(company["id"], empty),
                           "close_reviews": reviews.get(company["id"], 0),
                           "schedule_exceptions": exceptions.get(company["id"], 0)} for company in companies]}

