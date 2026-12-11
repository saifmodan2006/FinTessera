import pytest

from tests.test_accounting import APPROVER, OTHER, PREP, READ, client, url
from tests.test_bank_reconciliation import cash


REVIEW = "/settlements/stripe/review"
RECONCILE = "/settlements/stripe/reconcile"
HEADER = "automatic_payout_id,balance_transaction_id,currency,reporting_category,gross,fee,net,order_id\n"
CHARGE = "po_example,txn_charge,inr,charge,10000,250,9750,order_example\n"
REFUND = "po_example,txn_refund,inr,refund,-1000,0,-1000,\n"
REPORT = HEADER + CHARGE + REFUND


def test_stripe_payout_reconciles_exact_bank_and_approved_journal_evidence(client):
    pending = client.post(REVIEW, headers=READ, json={"csv_text": REPORT})
    assert pending.status_code == 200, pending.text
    assert pending.json()["expected_payout_minor"] == 875000
    assert pending.json()["status"] == "pending"
    assert pending.json()["missing_order_ids"] == ["txn_refund"]
    journals = [cash(client, "Stripe customer receipts", 1000000),
                cash(client, "Stripe customer partial refund", -100000),
                cash(client, "Stripe processing fee", -25000)]
    statement = (
        b"reference,booked,amount,memo\n"
        b"STRIPE-001,2026-07-23,8750.00,Stripe payout\n"
        b"STRIPE-002,2026-07-23,8751.00,Second bank record\n"
    )
    imported = client.post("/bank/import", headers={**PREP, "Content-Type": "text/csv"}, content=statement)
    assert imported.status_code == 201, imported.text
    payload = {"csv_text": REPORT, "transactions": {
        "txn_charge": {"gross": journals[0], "fee": journals[2]},
        "txn_refund": {"gross": journals[1]},
    }, "selection": {"bank_references": ["stripe-001"], "journal_ids": journals, "allow_mixed_sign": True}}
    assert client.post(RECONCILE, headers=PREP, json=payload).status_code == 403
    assert client.post(RECONCILE, headers=OTHER, json=payload).status_code == 403
    wrong_statement = {**payload, "selection": {**payload["selection"], "bank_references": ["stripe-002"]}}
    assert client.post(RECONCILE, headers=APPROVER, json=wrong_statement).status_code == 409
    wrong_journals = {**payload, "transactions": {
        "txn_charge": {"gross": journals[0], "fee": journals[1]},
        "txn_refund": {"gross": journals[2]},
    }}
    assert client.post(RECONCILE, headers=APPROVER, json=wrong_journals).status_code == 409
    matched = client.post(RECONCILE, headers=APPROVER, json=payload)
    assert matched.status_code == 201, matched.text
    batch = matched.json()
    evidence = batch["evidence"]["settlement"]
    assert batch["evidence"]["bank_net_minor"] == evidence["expected_payout_minor"] == 875000
    for journal in journals:
        verified = client.get(f"/journals/{journal}/verification", headers=READ).json()
        assert evidence["journal_digests"][journal] == verified["observed_digest"]
    assert client.post(RECONCILE, headers=APPROVER, json=payload).status_code == 409
    assert client.post(REVIEW, headers=READ, json={"csv_text": REPORT}).json()["status"] == "matched"
    assert client.post(REVIEW, headers=OTHER, json={"csv_text": REPORT}).json()["status"] == "pending"
    path = "/bank/match-batches/" + batch["id"]
    assert client.get(path, headers=OTHER).status_code == 404
    assert client.get(path, headers=READ).json() == batch
    lookup = "/settlements/stripe/po_example"
    assert client.get(lookup, headers=READ).json() == batch
    assert client.get(lookup, headers=OTHER).json() == {"payout_id": "po_example", "status": "unrecorded"}
    assert client.post(path + "/release", headers=APPROVER, json={"reason": "Review the match again"}).status_code == 200
    other_payout = {**payload, "csv_text": REPORT.replace("po_example", "po_other")}
    assert client.post(RECONCILE, headers=APPROVER, json=other_payout).status_code == 409
    assert client.post(REVIEW, headers=READ, json={"csv_text": REPORT}).json()["status"] == "released"
    rematch = client.post(RECONCILE, headers=APPROVER, json=payload)
    assert rematch.status_code == 201, rematch.text
    assert rematch.json()["id"] != batch["id"]


@pytest.mark.parametrize("report", [
    REPORT + REFUND,
    REPORT.replace("9750", "9749"),
    REPORT.replace("-1000", "-1000.001"),
    REPORT.replace("inr", "usd"),
    REPORT.replace("po_example,txn_refund", "po_other,txn_refund"),
    REPORT.replace("refund,-1000", "unknown,-1000"),
])
def test_stripe_review_rejects_invalid_payout_evidence(client, report):
    result = client.post(REVIEW, headers=READ, json={"csv_text": report})
    assert result.status_code == 422, result.text


def test_stripe_review_includes_chargeback_in_pending_net(client):
    dispute = "po_example,txn_dispute,inr,dispute,-500,50,-550,order_example\n"
    evidence = client.post(REVIEW, headers=READ, json={"csv_text": REPORT + dispute}).json()
    assert evidence["expected_payout_minor"] == 820000
    assert evidence["status"] == "pending"
