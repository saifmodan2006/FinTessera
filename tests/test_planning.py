from tests.test_accounting import OTHER, PREP, READ, SAMPLE, client, url
from tests.test_subledger import settle


def test_monthly_and_annual_budget_variance_uses_period_journals(client):
    path = "/planning/budgets/private-plan"
    original = {"title": "Fixture operating plan", "year_start": "2026-04-01", "granularity": "monthly",
                "lines": [{"account": "4000", "month": 4, "amount_minor": 2_000_000},
                          {"account": "5000", "month": 4, "amount_minor": 600_000}]}
    payload = {"expected_version": 0, "definition": original}
    assert client.put(path, headers=READ, json=payload).status_code == 403
    assert client.put(path, headers=PREP, json=payload).status_code == 201
    assert client.put(path, headers=PREP, json=payload).status_code == 409
    report_path = path + "/1/variance?month=4"
    response = client.get(report_path, headers=READ)
    assert response.status_code == 200, response.text
    july = response.json()
    assert (july["start"], july["end"], july["prior_start"]) == ("2026-07-01", "2026-07-31", "2025-07-01")
    rows = {row["account"]: row for row in july["accounts"]}
    assert (rows["4000"]["actual_minor"], rows["4000"]["variance_minor"]) == (1_850_000, -150_000)
    assert (rows["5000"]["actual_minor"], rows["5000"]["variance_minor"]) == (645_000, 45_000)
    assert rows["1000"]["budget_minor"] is None
    assert rows["4000"]["prior_year_actual_minor"] == 0
    evidence = rows["4000"]["actual_evidence"]
    assert len(evidence) == 1 and evidence[0]["amount_minor"] == 1_850_000
    assert client.get(evidence[0]["verification_path"], headers=READ).json()["status"] == "verified"
    assert client.get(report_path, headers=OTHER).status_code == 404
    annual = {**original, "granularity": "annual", "lines": [{"account": "4000", "amount_minor": 10_000_000}]}
    assert client.put(path, headers=PREP, json={"expected_version": 1, "definition": annual}).status_code == 201
    assert client.get(path + "/2/variance?month=4", headers=READ).status_code == 422
    current = client.get(path + "/2/variance", headers=READ).json()
    assert (current["start"], current["end"]) == ("2026-04-01", "2027-03-31")
    assert client.get(report_path, headers=READ).json() == july


def test_forecast_scenarios_are_separate_from_posted_balances(client):
    rules = {"cash_accounts": ["1000"]}
    assert client.put("/reports/cash-flow/policies", headers=PREP,
                      json={"expected_version": 0, "rules": rules}).status_code == 201
    for number, direction, total, extra in [
        ("FORECAST-SALE", "sale", "200.00", {"due": "2026-07-20"}),
        ("FORECAST-PURCHASE", "purchase", "30.00", {}),
    ]:
        prepared = client.post("/documents/invoice", headers=PREP,
                               json={**SAMPLE, "number": number, "direction": direction, "total": total, **extra})
        assert prepared.status_code == 201, prepared.text
        settle(client, prepared.json())
    path = "/planning/cash-forecast?as_of=2026-07-10&horizon_days=30"
    base = client.get(path, headers=READ)
    assert base.status_code == 200, base.text
    projection = base.json()
    assert (projection["opening_cash_minor"], projection["projected_closing_cash_minor"]) == (2_950_000, 2_967_000)
    assert [row["date"] for row in projection["daily"]] == ["2026-07-20", "2026-07-24"]
    assert projection["status"] == "projection"
    conservative = client.get(path + "&scenario=conservative", headers=READ).json()
    assert conservative["assumptions"]["receipt_bps"] == 7500
    assert [row["date"] for row in conservative["daily"]] == ["2026-07-24", "2026-08-03"]
    assert conservative["projected_closing_cash_minor"] == 2_962_000
    optimistic = client.get(path + "&scenario=optimistic", headers=READ).json()
    assert optimistic["daily"][0]["date"] == "2026-07-17"
    assert client.get("/overview", headers=READ).json()["cash"] == 2_950_000
    assert client.get(path, headers=OTHER).status_code == 404
