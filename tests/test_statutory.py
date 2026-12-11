from fastapi.testclient import TestClient

from fintessera.api import create_app
from fintessera.db import database, migrate
from tests.test_accounting import READ, client, url
from tests.test_fixed_assets import credentials


PATH = "/statutory/evaluate"
BODY = {"jurisdiction": "IN", "rule_id": "gst.invoice-serial-format", "document_date": "2021-09-24",
        "purpose": "synthetic_evaluation", "evidence": {"serial": "AA/2021-19"}}


def test_statutory_rules_select_dated_snapshot_and_reproduce_evidence(client):
    listed = client.get("/statutory/rules", headers=READ)
    assert listed.status_code == 200, listed.text
    assert {row["version"] for row in listed.json()} == {"1.0.0", "1.1.0"}
    for rule in listed.json():
        for example in rule["expected_examples"]:
            request = {**BODY, "version": rule["version"], "document_date": rule["coverage_start"],
                       "evidence": example["input"]}
            result = client.post(PATH, headers=READ, json=request)
            assert result.status_code == 200, result.text
            report = result.json()
            assert report["result"] == example["expected"]
            assert report["review_status"] == "pending_professional_review"
            assert report["source_url"] == rule["source_url"]
            assert client.post(PATH, headers=READ, json=request).json()["evidence_sha256"] == report["evidence_sha256"]
    for bad in ({"document_date": "2026-07-01"}, {"version": "1.0.0"}, {"jurisdiction": "US"}):
        assert client.post(PATH, headers=READ, json={**BODY, **bad}).status_code == 404
    invalid = {**BODY, "evidence": {"serial": " A-1234567890123456 "}}
    result = client.post(PATH, headers=READ, json=invalid).json()["result"]
    assert result == {"status": "requires_review", "findings": ["length_exceeds_limit", "unsupported_characters"]}
    assert client.post(PATH, headers=READ, json={**BODY, "evidence": {"serial": 42}}).status_code == 422
    assert client.post(PATH, headers=READ, json={**BODY, "purpose": "accountant_review"}).status_code == 403


def test_rule_evaluation_limits_private_company_to_accountant_review(url):
    engine, sessions = database(url)
    migrate(engine)
    with sessions.begin() as db:
        _, (preparer, _, reader) = credentials(db, "Private rule evaluation")
    with TestClient(create_app(url)) as client:
        assert client.post(PATH, headers=preparer, json=BODY).status_code == 403
        request = {**BODY, "purpose": "accountant_review"}
        assert client.post(PATH, headers=reader, json=request).status_code == 403
        result = client.post(PATH, headers=preparer, json=request)
        assert result.status_code == 200 and result.json()["review_status"] == "pending_professional_review"
    engine.dispose()

