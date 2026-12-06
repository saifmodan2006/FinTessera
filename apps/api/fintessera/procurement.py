"""Compare normalized purchase orders, goods receipts and supplier invoice lines."""

from collections import defaultdict
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .schemas import Amount, Input, LIMIT, Reference


Quantity = Annotated[int, Field(strict=True, gt=0, le=1_000_000)]


class OrderLine(Input):
    number: Reference
    item: Reference
    quantity: Quantity
    unit_minor: Amount

    @model_validator(mode="after")
    def bounded_value(self):
        if self.quantity * self.unit_minor > LIMIT:
            raise ValueError("The purchase order line value exceeds the limit")
        return self


class SourceLine(Input):
    reference: Reference
    order: Reference
    supplier: Reference
    order_line: Reference
    item: Reference
    quantity: Quantity


class SupplierInvoiceLine(SourceLine):
    unit_minor: Amount
    net_minor: Amount

    @model_validator(mode="after")
    def bounded_value(self):
        if self.quantity * self.unit_minor > LIMIT:
            raise ValueError("The supplier invoice line value exceeds the limit")
        return self


class PurchaseMatch(Input):
    order: Reference
    supplier: Reference
    currency: Literal["INR"]
    order_lines: Annotated[list[OrderLine], Field(min_length=1, max_length=50)]
    receipts: Annotated[list[SourceLine], Field(max_length=100)]
    invoices: Annotated[list[SupplierInvoiceLine], Field(max_length=100)]

    @model_validator(mode="after")
    def unique_references(self):
        if len({line.number.casefold() for line in self.order_lines}) != len(self.order_lines):
            raise ValueError("Purchase order line numbers must be unique")
        for lines in (self.receipts, self.invoices):
            keys = {(line.reference.casefold(), line.order_line.casefold()) for line in lines}
            if len(keys) != len(lines):
                raise ValueError("A source document must have one normalized row per purchase order line")
        return self


def compare(data: PurchaseMatch):
    ordered = {line.number.casefold(): line for line in data.order_lines}
    receipts = defaultdict(list)
    invoices = defaultdict(list)
    exceptions = []
    for source, records, grouped in (("receipt", data.receipts, receipts), ("invoice", data.invoices, invoices)):
        for record in records:
            number = record.order_line.casefold()
            line = ordered.get(number)
            if record.order.casefold() != data.order.casefold() or record.supplier.casefold() != data.supplier.casefold():
                code = "order_or_supplier_mismatch"
            elif line is None:
                code = "unknown_order_line"
            elif record.item.casefold() != line.item.casefold():
                code = "item_mismatch"
            elif source == "invoice" and record.quantity * line.unit_minor > LIMIT:
                code = "comparison_amount_out_of_range"
            else:
                grouped[number].append(record)
                continue
            exceptions.append({"code": code, "source": source, "reference": record.reference, "order_line": record.order_line})

    result = []
    for key, line in ordered.items():
        receipt_rows, invoice_rows = receipts[key], invoices[key]
        received = sum(row.quantity for row in receipt_rows)
        invoiced = sum(row.quantity for row in invoice_rows)
        net = sum(row.net_minor for row in invoice_rows)
        for mismatch, code in (
            (received != line.quantity, "received_quantity_variance"),
            (invoiced != line.quantity, "invoiced_quantity_variance"),
            (invoiced > received, "invoiced_above_receipts"),
        ):
            if mismatch:
                exceptions.append({"code": code, "order_line": line.number})
        for row in invoice_rows:
            if row.unit_minor != line.unit_minor:
                exceptions.append({"code": "unit_price_variance", "order_line": line.number,
                                   "reference": row.reference, "difference_minor": row.unit_minor - line.unit_minor})
            if row.net_minor != row.quantity * row.unit_minor:
                exceptions.append({"code": "invoice_net_mismatch", "order_line": line.number,
                                   "reference": row.reference, "difference_minor": row.net_minor - row.quantity * row.unit_minor})
        result.append({"order_line": line.number, "item": line.item, "ordered_quantity": line.quantity,
                       "received_quantity": received, "invoiced_quantity": invoiced,
                       "ordered_net_minor": line.quantity * line.unit_minor, "invoice_net_minor": net,
                       "invoice_variance_minor": net - invoiced * line.unit_minor,
                       "receipts": [row.reference for row in receipt_rows], "invoices": [row.reference for row in invoice_rows]})
    return {"status": "review_required" if exceptions else "matched", "order": data.order,
            "supplier": data.supplier, "currency": data.currency, "lines": result, "exceptions": exceptions}
