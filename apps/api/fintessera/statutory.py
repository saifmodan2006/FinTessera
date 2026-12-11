"""Versioned, dated statutory evidence checks with explicit review limits."""

from dataclasses import dataclass
from datetime import date
import re
from typing import Annotated, Callable, Literal

from pydantic import ConfigDict, Field, ValidationError

from . import ledger
from .models import Workspace
from .schemas import Input, PostingDate


class RuleSelection(Input):
    jurisdiction: Annotated[str, Field(pattern=r"^[A-Z]{2}(-[A-Z0-9]{1,8})?$")]
    rule_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9.-]{1,79}$")]
    document_date: PostingDate
    version: Annotated[str, Field(pattern=r"^[1-9][0-9]*\.[0-9]+\.[0-9]+$")] | None = None


class Evaluation(RuleSelection):
    purpose: Literal["synthetic_evaluation", "accountant_review"]
    evidence: dict


class InvoiceSerial(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    serial: Annotated[str, Field(strict=True, min_length=1, max_length=120)]


class SerialResult(Input):
    status: Literal["matches_format", "requires_review"]
    findings: list[Literal["length_exceeds_limit", "unsupported_characters"]]


def invoice_serial(data):
    findings = []
    if len(data.serial) > 16:
        findings.append("length_exceeds_limit")
    if not re.fullmatch(r"[A-Za-z0-9/-]+", data.serial):
        findings.append("unsupported_characters")
    return SerialResult(status="requires_review" if findings else "matches_format", findings=findings)


@dataclass(frozen=True)
class Rule:
    jurisdiction: str
    rule_id: str
    version: str
    coverage_start: date
    coverage_end: date
    source_url: str
    source_locator: str
    review_status: Literal["pending_professional_review"]
    procedure: str
    input_schema: type[Input]
    output_schema: type[Input]
    evaluate: Callable[[Input], Input]
    examples: tuple

    def describe(self):
        return {
            "jurisdiction": self.jurisdiction, "rule_id": self.rule_id, "version": self.version,
            "coverage_start": self.coverage_start.isoformat(), "coverage_end": self.coverage_end.isoformat(),
            "source_url": self.source_url, "source_locator": self.source_locator, "review_status": self.review_status,
            "procedure": self.procedure, "input_schema": self.input_schema.model_json_schema(),
            "output_schema": self.output_schema.model_json_schema(),
            "expected_examples": [{"input": {"serial": data}, "expected": result} for data, result in self.examples],
        }


def serial_snapshot(version, snapshot, source):
    return Rule(
        "IN", "gst.invoice-serial-format", version, snapshot, snapshot, source, "CGST Rules, rule 46(b)",
        "pending_professional_review", "Check the invoice serial length and permitted characters.",
        InvoiceSerial, SerialResult, invoice_serial,
        (("\u0041/2021-15", {"status": "matches_format", "findings": []}),
         ("A_123", {"status": "requires_review", "findings": ["unsupported_characters"]})),
    )


RULES = (
    serial_snapshot("1.0.0", date(2017, 12, 30), "https://cbic-gst.gov.in/pdf/cgst-rules-30122017.pdf"),
    serial_snapshot("1.1.0", date(2021, 9, 24), "https://cbic-gst.gov.in/pdf/24092021-CGST-Rules-2017-Part-A-Rules.pdf"),
)


def select_rule(selection):
    matches = [rule for rule in RULES if rule.jurisdiction == selection.jurisdiction and rule.rule_id == selection.rule_id
               and rule.coverage_start <= selection.document_date <= rule.coverage_end
               and selection.version in (None, rule.version)]
    if len(matches) != 1:
        raise ledger.LedgerError("No unique source snapshot covers that rule, date and version", 404)
    return matches[0]


def evaluate(db, actor, request):
    if request.purpose == "synthetic_evaluation":
        if not db.get(Workspace, actor.tenant).synthetic:
            raise ledger.LedgerError("Synthetic rule evaluation requires a synthetic workspace", 403)
    elif actor.role not in {"preparer", "approver"}:
        raise ledger.LedgerError("Rule evidence review requires a company accountant or approver", 403)
    rule = select_rule(request)
    try:
        evidence = rule.input_schema.model_validate(request.evidence)
    except ValidationError:
        raise ledger.LedgerError("Evidence does not satisfy the selected rule input schema", 422) from None
    result = rule.output_schema.model_validate(rule.evaluate(evidence)).model_dump(mode="json")
    basis = {"jurisdiction": rule.jurisdiction, "rule_id": rule.rule_id, "version": rule.version,
             "document_date": request.document_date.isoformat(), "input": evidence.model_dump(mode="json"),
             "review_status": rule.review_status, "source_url": rule.source_url, "result": result}
    return {**basis, "evidence_sha256": ledger.digest(basis)}

