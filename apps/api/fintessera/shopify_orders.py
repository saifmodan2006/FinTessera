"""Read Shopify's order export and compare it with posted sales invoices."""

import csv
from hashlib import sha256
from io import StringIO
import re
from typing import Annotated
from uuid import UUID

from pydantic import Field
from sqlalchemy import select

from . import inventory, ledger, subledger
from .schemas import Input, PostingDate, to_minor_or_zero

ORDER_NAME = re.compile(r"[#A-Za-z0-9][A-Za-z0-9_.#/-]{0,79}")
MONEY_COLUMNS = {
    "Subtotal": "subtotal_minor", "Shipping": "shipping_minor", "Taxes": "tax_minor",
    "Total": "total_minor", "Discount Amount": "discount_minor",
}
REQUIRED = frozenset({"Name", "Currency", "Financial Status", "Lineitem quantity", "Lineitem SKU", *MONEY_COLUMNS})
FINANCIAL_STATES = {
    "paid", "pending", "authorized", "partially_paid", "partially_refunded", "refunded", "voided", "expired",
}


class OrderExport(Input):
    csv_text: Annotated[str, Field(min_length=1, max_length=100_000)]
    through: PostingDate
    invoices: Annotated[dict[str, UUID], Field(max_length=50)] = Field(default_factory=dict)
    stock_issues: Annotated[dict[str, list[UUID]], Field(max_length=50)] = Field(default_factory=dict)
    sku_mapping: Annotated[dict[str, inventory.Code], Field(max_length=500)] = Field(default_factory=dict)


def parse_orders(raw):
    reader = csv.DictReader(StringIO(raw.removeprefix("\ufeff"), newline=""), strict=True)
    orders = {}
    active = None
    try:
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not REQUIRED.issubset(fields):
            raise ValueError("Use the Shopify order export with currency, amount and line item columns")
        for index, row in enumerate(reader):
            if index == 500 or None in row or any(value is None for value in row.values()):
                raise ValueError("Use a complete CSV with at most 500 line items")
            name = row["Name"] or active
            if not name or not ORDER_NAME.fullmatch(name):
                raise ValueError("Expected a Shopify order number before its line items")
            has_header = any(row[key] for key in ("Currency", "Financial Status", *MONEY_COLUMNS))
            if has_header:
                if not row["Name"] or name in orders or len(orders) == 50:
                    raise ValueError("Use at most 50 distinct Shopify order headers")
                if row["Currency"].casefold() != "inr" or row["Financial Status"] not in FINANCIAL_STATES:
                    raise ValueError("Use supported INR Shopify orders with a financial status")
                amounts = {field: to_minor_or_zero(row[column]) for column, field in MONEY_COLUMNS.items()}
                if min(amounts.values()) < 0:
                    raise ValueError("Shopify order totals cannot be negative")
                orders[name] = {**amounts, "order_number": name, "financial_status": row["Financial Status"], "lines": []}
                active = name
            elif name != active:
                raise ValueError("Additional Shopify line items must follow their own order header")
            quantity = row["Lineitem quantity"]
            sku = row["Lineitem SKU"]
            if not re.fullmatch(r"[1-9][0-9]{0,5}", quantity) or len(sku) > 80 or (sku and not sku.isprintable()):
                raise ValueError("Shopify line items require a whole positive quantity and a valid SKU")
            orders[name]["lines"].append({"sku": sku or None, "quantity_units": int(quantity)})
    except (ValueError, csv.Error) as error:
        raise ledger.LedgerError(str(error), 422) from error
    if not orders:
        raise ledger.LedgerError("No Shopify orders were supplied", 422)
    return orders


def review(db, tenant, report):
    orders = parse_orders(report.csv_text)
    if report.invoices.keys() - orders.keys() or len(set(report.invoices.values())) != len(report.invoices):
        raise ledger.LedgerError("A posted invoice may be assigned to only one order in the export", 422)
    selected = [str(identifier) for identifiers in report.stock_issues.values() for identifier in identifiers]
    if report.stock_issues.keys() - orders.keys() or len(selected) > 500 or len(selected) != len(set(selected)):
        raise ledger.LedgerError("Assign each stock issue to one order only", 422)
    issues = list(db.scalars(select(inventory.StockEntry).where(
        inventory.StockEntry.tenant == tenant, inventory.StockEntry.journal_id.in_(selected),
        inventory.StockEntry.booked <= report.through, inventory.StockEntry.action == "issue",
    ))) if selected else []
    reversals = set(db.scalars(select(inventory.StockEntry.reversal_of).where(
        inventory.StockEntry.tenant == tenant, inventory.StockEntry.reversal_of.in_(selected),
        inventory.StockEntry.booked <= report.through,
    ))) if selected else set()
    issue_by_id = {issue.journal_id: issue for issue in issues if issue.journal_id not in reversals}
    for name, order in orders.items():
        order["missing_sku_lines"] = sum(line["sku"] is None for line in order["lines"])
        quantities = {}
        for line in order["lines"]:
            if line["sku"]:
                quantities[line["sku"]] = quantities.get(line["sku"], 0) + line["quantity_units"]
        assigned = report.stock_issues.get(name, [])
        movements = [issue_by_id.get(str(identifier)) for identifier in assigned]
        evidence = []
        for movement in movements:
            if movement is None:
                continue
            item = inventory.product(db, tenant, movement.sku)
            verification = ledger.verification(db, tenant, movement.journal_id)
            if verification["status"] != "verified":
                raise ledger.LedgerError("The selected inventory journal failed verification", 409)
            evidence.append({"journal_id": movement.journal_id, "sku": movement.sku,
                             "quantity_units": -movement.quantity_delta, "quantity_digits": item.definition["quantity_digits"],
                             "cogs_minor": -movement.value_delta, "digest": verification["observed_digest"]})
        actual = {}
        for movement in evidence:
            sku = movement["sku"]
            actual[sku] = actual.get(sku, 0) + movement["quantity_units"]
        expected = {}
        for sku, quantity in quantities.items():
            mapped = report.sku_mapping.get(sku, sku)
            product = db.get(inventory.Product, (tenant, mapped))
            if product is not None:
                expected[mapped] = expected.get(mapped, 0) + quantity * 10 ** product.definition["quantity_digits"]
        mapped_count = sum(db.get(inventory.Product, (tenant, report.sku_mapping.get(sku, sku))) is not None for sku in quantities)
        order["inventory"] = {
            "status": ("unavailable" if len(evidence) != len(assigned) else
                       "missing_sku" if order["missing_sku_lines"] or mapped_count != len(quantities) else
                       "unassigned" if not assigned else
                       "matched" if expected == actual else "quantity_difference"),
            "expected_units": expected, "issues": evidence, "cogs_minor": sum(row["cogs_minor"] for row in evidence),
        }
        identifier = report.invoices.get(name)
        order["invoice_status"] = "missing_invoice"
        order["missing_sku_lines"] = sum(line["sku"] is None for line in order["lines"])
        if identifier is None:
            continue
        try:
            invoice = subledger.invoice_state(db, tenant, str(identifier), report.through)
        except ledger.LedgerError as error:
            if error.status != 404:
                raise
            order["invoice_status"] = "invoice_unavailable"
            continue
        if invoice["direction"] != "sale" or invoice.get("fx"):
            order["invoice_status"] = "invoice_unavailable"
            continue
        order["invoice"] = {key: invoice[key] for key in ("id", "number", "journal_id", "total", "paid", "remaining")}
        order["invoice_difference_minor"] = order["total_minor"] - invoice["total"]
        order["invoice_status"] = "amount_difference" if order["invoice_difference_minor"] else "matched"
    return {"currency": "INR", "precision": 2, "sha256": sha256(report.csv_text.encode("utf-8")).hexdigest(),
            "order_total_minor": sum(order["total_minor"] for order in orders.values()), "orders": list(orders.values())}
