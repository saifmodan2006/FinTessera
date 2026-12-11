"""Independently specified PostgreSQL acceptance for accounting modules."""

from golden import APPROVER, OTHER, PREP, READER, request


def run(api):
    def prepare(path, payload):
        return request(api, path, token=PREP, payload=payload, status=201)

    def posted(path, payload):
        draft = prepare(path, payload)
        run_path = f"/runs/{draft['id']}"
        request(api, run_path + "/approve", token=PREP, payload={"digest": draft["digest"]}, status=403)
        approval = request(api, run_path + "/approve", token=APPROVER, payload={"digest": draft["digest"]})
        result = request(api, run_path + "/execute", token=APPROVER, payload={"token": approval["token"]})
        journal = result["journal"]
        verification = request(api, f"/journals/{journal['id']}/verification", token=READER)
        assert verification["status"] == "verified" and verification["journal"] == journal
        return journal

    prepare("/assets/categories", {"code": "gold-equipment", "name": "Golden equipment", "cost": "1510",
                                  "accumulated": "1591", "depreciation": "5110", "disposal_loss": "5111",
                                  "disposal_gain": "4110"})
    asset = prepare("/assets", {"reference": "GOLD-ASSET", "name": "Golden machine", "category": "gold-equipment",
                               "acquired": "2026-04-01", "available": "2026-04-01", "cost_minor": 12000000,
                               "residual_minor": 1200000, "life_years": 5, "method": "straight_line", "location": "Workshop"})
    path = f"/assets/{asset['id']}/drafts"
    posted(path, {"action": "capitalize", "booked": "2026-04-01", "offset_account": "1000", "reference": "GOLD-CAP"})
    depreciation = posted(path, {"action": "depreciate", "booked": "2027-03-31", "reference": "GOLD-DEP"})
    register = request(api, "/assets?through=2027-03-31", token=READER)
    record = next(row for row in register["assets"] if row["id"] == asset["id"])
    assert register["status"] == "matched" and record["book_value_minor"] == 9840000
    assert sum(row["credit"] for row in depreciation["lines"] if row["account"] == "1591") == 2160000
    request(api, f"/assets/{asset['id']}/schedule?through=2027-03-31", token=OTHER, status=404)

    prepare("/inventory/products", {"sku": "gold-stock", "name": "Golden stock", "unit": "each",
                                     "quantity_digits": 0, "control": "1310", "cogs": "5210", "variance": "5211"})
    prepare("/inventory/warehouses", {"code": "gold-store", "name": "Golden store"})
    path = "/inventory/products/gold-stock/drafts"
    for action, day, amount, account in (("opening", "01", 100000, "3000"), ("purchase", "02", 140000, "1000")):
        posted(path, {"action": action, "booked": "2026-10-" + day, "warehouse": "gold-store",
                      "quantity_units": 10, "reference": "gold-" + action, "amount_minor": amount, "offset_account": account})
    issue = posted(path, {"action": "issue", "booked": "2026-10-03", "warehouse": "gold-store",
                          "quantity_units": 5, "reference": "gold-issue"})
    stock = request(api, "/inventory?through=2026-10-03&sku=gold-stock", token=READER)
    [product] = stock["products"]
    assert stock["status"] == "matched" and product["quantity_units"] == 15
    assert product["stock_value_minor"] == product["ledger_value_minor"] == 180000
    assert sum(row["debit"] for row in issue["lines"] if row["account"] == "5210") == 60000

    for day, rate in (("01", "80"), ("02", "82")):
        request(api, "/fx/rates", token=APPROVER, status=201, payload={
            "booked": "2027-01-" + day, "currency": "USD", "inr_per_unit": rate, "source": "Golden synthetic rates"})
    invoice = posted("/fx/invoices", {"booked": "2027-01-01", "currency": "USD", "amount": "100.00",
                     "number": "GOLD-FX-BANK", "party": "Synthetic customer", "direction": "sale"})
    settlement = posted("/fx/settlements", {"booked": "2027-01-02", "invoice_id": invoice["run_id"],
                        "currency": "USD", "amount": "40.00", "reference": "gold-fx-partial"})
    fee = posted("/bank/foreign/journal-drafts", {"booked": "2027-01-02", "currency": "USD", "amount": "1.00",
                 "action": "fee", "counterpart": "5000", "reference": "gold-fx-fee"})
    prepare("/bank/foreign/import", {"rows": [{"booked": "2027-01-02", "currency": "USD", "amount": "39.00",
                                             "direction": "credit", "reference": "gold-fx-payout"}]})
    choice = {"bank_references": ["gold-fx-payout"], "journal_ids": [settlement["id"], fee["id"]], "allow_mixed_sign": True}
    batch = request(api, "/bank/foreign/match-batches", token=APPROVER, payload=choice, status=201)
    foreign = batch["evidence"]["foreign"]
    assert foreign["bank_original_minor"] == 3900 and batch["evidence"]["bank_net_minor"] == 319800
    assert foreign["residual_original_minor"] == foreign["residual_inr_minor"] == 0
    before = request(api, "/reports", token=READER)
    case = prepare("/accounting-cases", {"category": "foreign_currency", "severity": "medium",
                   "title": "Golden foreign evidence review", "period_start": "2027-01-01", "period_end": "2027-01-31",
                   "sources": [{"kind": "bank", "reference": "gold-fx-payout"}], "notes": "Review converted source lines."})
    request(api, "/accounting-cases/assign", token=PREP, payload={
        "cases": [{"id": case["id"], "version": 1}], "assignee": "demo-preparer", "reviewer": "demo-approver", "due": "2027-02-10"})
    root = f"/accounting-cases/{case['id']}"
    request(api, root + "/submit", token=PREP, payload={"version": 2, "notes": "Verified source balance."})
    request(api, root + "/resolve", token=PREP, payload={"version": 3, "notes": "Self-review forbidden."}, status=403)
    resolved = request(api, root + "/resolve", token=APPROVER, payload={"version": 3, "notes": "Independently reconciled."})
    assert resolved["state"] == "resolved" and request(api, "/reports", token=READER) == before
    assert before["debits"] == before["credits"]

    stripe_csv = (
        "automatic_payout_id,balance_transaction_id,currency,reporting_category,gross,fee,net,order_id\n"
        "po_golden,txn_payment,inr,charge,10000,250,9750,order_golden\n"
        "po_golden,txn_refund,inr,refund,-1000,0,-1000,order_golden\n"
    )
    day = "2027-02-14"
    invoice = posted("/documents/invoice", {"direction": "sale", "total": "10000.00", "booked": day,
                     "number": "GOLD-STRIPE-SALE", "currency": "INR", "party": "Golden retail customer"})
    payment = posted("/payments", {"invoice_id": invoice["run_id"], "amount": 1000000, "booked": day,
                     "reference": "GOLD-STRIPE-CASH"})
    refund, processing_fee = (
        posted("/runs", {"reference": reference, "proposal": {"booked": day, "memo": reference,
                         "lines": [{"account": debit, "debit": amount}, {"account": "1000", "credit": amount}]}})
        for reference, debit, amount in (("GOLD-STRIPE-REFUND", "4000", 100000), ("GOLD-STRIPE-FEE", "5000", 25000))
    )
    request(api, "/bank/import", token=PREP, content_type="text/csv", status=201, payload=(
        b"reference,booked,amount,memo\nGOLD-STRIPE,2027-02-15,8750.00,Synthetic Stripe bank payout\n"
    ))
    stripe_selection = {"csv_text": stripe_csv,
                        "transactions": {"txn_payment": {"gross": payment["id"], "fee": processing_fee["id"]},
                                         "txn_refund": {"gross": refund["id"]}},
                        "selection": {"bank_references": ["gold-stripe"], "allow_mixed_sign": True,
                                      "journal_ids": [payment["id"], refund["id"], processing_fee["id"]]}}
    stripe_before = request(api, "/reports", token=READER)
    stripe = request(api, "/settlements/stripe/reconcile", token=APPROVER, payload=stripe_selection, status=201)
    bank = stripe["evidence"]
    assert bank["bank_net_minor"] == bank["cash_net_minor"] == bank["settlement"]["expected_payout_minor"] == 875000
    assert request(api, "/settlements/stripe/po_golden", token=READER) == stripe
    assert request(api, "/settlements/stripe/po_golden", token=OTHER)["status"] == "unrecorded"
    request(api, "/settlements/stripe/reconcile", token=APPROVER, payload=stripe_selection, status=409)
    assert request(api, "/reports", token=READER) == stripe_before
    assert stripe_before["debits"] == stripe_before["credits"]
    return {"fixed_assets": {"first_year_depreciation_minor": 2160000, "carrying_minor": record["book_value_minor"],
                             "reconciliation": register["status"]},
            "inventory": {"quantity_units": product["quantity_units"], "valuation_minor": product["stock_value_minor"],
                          "cogs_minor": 60000, "reconciliation": stock["status"]},
            "foreign_bank": {"currency": foreign["currency"], "original_minor": foreign["bank_original_minor"],
                             "base_minor": batch["evidence"]["bank_net_minor"], "residual_inr_minor": foreign["residual_inr_minor"]},
            "exception": {"status": resolved["state"], "self_review_denied": True, "ledger_unchanged": True},
            "stripe": {"payout_minor": bank["bank_net_minor"], "journal_count": len(bank["cash_journals"]),
                       "reconciliation": stripe["status"], "ledger_unchanged": True}}
