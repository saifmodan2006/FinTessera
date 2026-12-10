export type JournalLine = { account: string; debit?: number; credit?: number };
export type Proposal = { booked: string; memo: string; currency: "INR"; lines: JournalLine[] };
export type Workspace = { id: string; name: string; currency: "INR"; synthetic: boolean; user: string;
  role: "preparer" | "approver" | "reader" };
export type TrialBalance = { currency: "INR"; through: string | null; asset: number; liability: number;
  equity: number; revenue: number; expense: number; profit: number; debits: number; credits: number;
  accounts: { code: string; account: string; type: string; debit: number; credit: number; balance: number }[] };
export type ReportEvidence = {
  totals: TrialBalance;
  contribution_limit: number;
  truncated: boolean;
  contributions: { account: string; journal: string; booked: string; debit_minor: number;
    credit_minor: number; trace_path: string }[];
};
export type CashFlowActivity = "operating" | "investing" | "financing";
export type FixedAsset = {
  id: string; reference: string; name: string; category: string; acquired: string; available: string;
  cost_minor: number; residual_minor: number; life_years: number; annual_rate_bps: number | null;
  method: "straight_line" | "reducing_balance"; location: string; status: "registered" | "active" | "disposed";
  capitalized_minor: number; accumulated_minor: number; book_value_minor: number;
  journals: {id: string; action: "capitalize" | "depreciate" | "dispose" | "retire"; booked: string;
    reversal_id: string | null; verification_path: string}[];
};
export type CashFlowJournal = {
  journal_id: string; booked: string; amount_minor: number; cash_accounts: Record<string, number>;
  reversal_of: string | null; verification_path: string;
};
export type CashFlow = {
  format: "fintessera.cash-flow/v1"; method: "direct"; start: string; end: string;
  currency: "INR"; minor_unit_digits: 2; policy_version: number; status: "reconciled" | "needs_review";
  opening_cash_minor: number; closing_cash_minor: number; net_movement_minor: number;
  activity_minor: Record<CashFlowActivity, number>; unclassified_minor: number;
  opening_evidence: CashFlowJournal[];
  movements: (CashFlowJournal & {activity: CashFlowActivity | "internal_transfer"; classification: "account" | "journal" | "cash_accounts"; transfer_minor?: number})[];
  exceptions: (CashFlowJournal & {reason: string; counter_accounts: string[]})[];
};
export type ConnectorCapability = { id: string; capabilities: string[]; verification: string };
export type MigrationCurrency = "INR" | "USD" | "EUR" | "GBP" | "JPY" | "BHD";
export type MigrationExport = {
  accounts: {code: string; kind: "asset" | "liability" | "equity" | "revenue" | "expense"}[];
  opening_balances: {account: string; currency: MigrationCurrency; amount_minor: number}[];
  journals: {external_id: string; booked: string; currency: MigrationCurrency; account: string;
    debit_minor: number; credit_minor: number}[];
  invoices: {external_id: string; booked: string; currency: MigrationCurrency; party: string; direction: "purchase" | "sale";
    total_minor: number; journal_id: string | null}[];
  allocations: {external_id: string; invoice_id: string; journal_id: string; currency: MigrationCurrency; amount_minor: number}[];
  periods: {start: string; end: string; locked: boolean}[];
};
export type MigrationComparison = {
  source: MigrationExport; target: MigrationExport;
  account_mapping?: Record<string, string>; tolerance_minor?: Partial<Record<MigrationCurrency, number>>;
};
export type MigrationReport = {
  format: "fintessera.migration-verification/v1"; status: "matched" | "differences";
  fingerprints: {source: string; target: string; configuration: string};
  counts: Record<string, {source: number; target: number}>;
  severity: Record<"critical" | "error" | "info", number>;
  findings: {severity: "critical" | "error" | "info"; category: string; key: string;
    source: unknown; target: unknown; side: "source" | "target" | null}[];
};
export type AgingTotals = { outstanding_minor: number; invoice_count: number; unknown_due: number;
  current: number; overdue_1_30: number; overdue_31_60: number; overdue_61_90: number; overdue_91_plus: number };
export type InvoiceAging = AgingTotals & { as_of: string; direction: "purchase" | "sale"; currency: "INR";
  parties: (AgingTotals & { party: string })[] };
export type Simulation = { currency: "INR"; digest: string; changes: Record<string, number>;
  profit_change: number; debits: number; credits: number; through: string;
  accounts: {code: string; before: number; change: number; after: number}[] };
export type Verification = { status: "verified" | "failed"; expected_digest: string; observed_digest: string;
  journal: Proposal & { id: string; run_id: string; source: string; reversal_of: string | null };
  source_evidence: Record<string, unknown>; prepared_by: string; approved_by: string | null };
export type AssistantRun = {
  id: string; request: string; status: "proposed" | "needs_clarification" | "completed" | "review_required";
  steps: { agent: string; purpose: string; tool: string; skill: string; mcp_tool: string }[];
  inference: { provider: string; requested_provider: string; model: string | null; model_calls: number;
    usage: Record<string, number>; elapsed_ms?: number; fallback?: string };
  accounting_impact: string; approval: string; clarification: string | null;
  results?: { agent: string; tool: string; result: Record<string, unknown>; elapsed_ms?: number }[];
  review?: string[];
};

export class FinTessera {
  constructor(options: { origin?: string; token: string });
  workspace(): Promise<Workspace>;
  trialBalance(through?: string): Promise<TrialBalance>;
  reportEvidence(through?: string): Promise<ReportEvidence>;
  cashFlow(start: string, end: string, policyVersion?: number): Promise<CashFlow>;
  fixedAssets(through: string): Promise<{format: "fintessera.fixed-assets/v1"; status: "matched" | "difference"; currency: "INR";
    minor_unit_digits: 2; through: string; assets: FixedAsset[]; controls: {account: string; register_minor: number;
      ledger_minor: number; difference_minor: number}[]}>;
  assetSchedule(assetId: string, through: string): Promise<{asset: FixedAsset; currency: "INR"; minor_unit_digits: 2;
    through: string; depreciation_due_minor: number; projected_schedule: {start: string; end: string; planned_minor: number}[]}>;
  invoices(): Promise<{id: string; journal_id: string; number: string; party: string; booked: string;
    due?: string; currency: "INR"; direction: "purchase" | "sale"; total: number; paid: number; remaining: number}[]>;
  invoiceAging(direction: "purchase" | "sale", asOf: string): Promise<InvoiceAging>;
  exceptions(): Promise<{kind: string; reference: string; title: string; state: string; action: string}[]>;
  connectors(): Promise<ConnectorCapability[]>;
  verifyMigration(comparison: MigrationComparison): Promise<MigrationReport>;
  assistantProviders(): Promise<{ id: string; model: string | null }[]>;
  planChecks(task: { request: string; provider?: string; synthetic_consent?: boolean; previous?: string }): Promise<AssistantRun>;
  runChecks(id: string): Promise<AssistantRun>;
  getCheckRun(id: string): Promise<AssistantRun>;
  workflowRuns(): Promise<{id: string; slug: string; version: number; status: string; checkpoint: number; results: unknown[]}[]>;
  workflowSchedules(): Promise<{id: string; slug: string; version: number; every_seconds: number; next_due: number; enabled: boolean}[]>;
  quoteForeign(quote: {booked: string; currency: "USD" | "EUR" | "GBP" | "JPY" | "BHD"; amount: string}):
    Promise<{base_currency: "INR"; base_minor: number; original_minor: number; original_precision: number;
      rounding: "half_even"; rate: {booked: string; currency: string; inr_per_unit: string; source: string}}>;
  evidence(journalId: string): Promise<{journal: string; currency: string; nodes: {id: string; kind: string; label: string; detail: Record<string, unknown>}[];
    edges: {from: string; to: string; relation: string}[]}>;
  simulate(proposal: Proposal): Promise<Simulation>;
  verify(journalId: string): Promise<Verification>;
}
