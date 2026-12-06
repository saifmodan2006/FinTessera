from typing import Any, Literal

from typing_extensions import TypedDict


class Company(TypedDict):
    id: str
    name: str
    currency: str
    synthetic: bool


class ChartAccount(TypedDict):
    code: str
    name: str
    kind: str


class EntryLine(TypedDict):
    account: str
    debit: int
    credit: int


class PostedEntry(TypedDict):
    id: str
    run_id: str
    source: str
    reversal_of: str | None
    booked: str
    memo: str
    currency: str
    lines: list[EntryLine]


class AccountTotal(TypedDict):
    code: str
    account: str
    type: str
    debit: int
    credit: int
    balance: int


class TrialBalance(TypedDict):
    currency: str
    through: str | None
    accounts: list[AccountTotal]
    debits: int
    credits: int
    profit: int
    asset: int
    liability: int
    equity: int
    revenue: int
    expense: int


class BalanceImpact(TypedDict):
    code: str
    before: int
    change: int
    after: int


class Simulation(TypedDict):
    currency: str
    changes: dict[str, int]
    through: str
    accounts: list[BalanceImpact]
    profit_change: int
    debits: int
    credits: int
    digest: str


class Verification(TypedDict):
    status: Literal["verified", "failed"]
    expected_digest: str
    observed_digest: str
    journal: PostedEntry
    source_evidence: dict[str, Any]
    prepared_by: str
    approved_by: str | None
