export type WorkspaceIdentity = {
  id: string; name: string; currency: "INR"; synthetic: boolean; user: string; role: "preparer" | "approver" | "reader";
  portfolio_view?: boolean;
};
export type Portfolio = {
  organization: { id: string; name: string } | null;
  home: string;
  companies: Pick<WorkspaceIdentity, "id" | "name" | "role">[];
  can_manage?: boolean;
};
export type Line = { account: string; debit: number; credit: number };
export type Proposal = { booked: string; memo: string; currency: string; lines: Line[] };
export type Run = { id: string; source: string; proposal: Proposal; status: string; digest: string; journal_id?: string;
  expires: number | null; approved_by: string | null; prepared_by: string; evidence: Record<string, unknown> };
export type Journal = Proposal & { id: string; source: string; reversal_of: string | null };
export type Account = { code: string; account: string; type: string; debit: number; credit: number; balance: number };
export type Totals = { accounts: Account[]; asset: number; liability: number; equity: number; revenue: number;
  expense: number; profit: number; debits: number; credits: number };
export type Overview = { cash: number; receivables: number; payables: number; revenue: number;
  expenses: number; pending: number; unmatched: number };
export type Bank = { reference: string; booked: string; amount: number; memo: string; status: string;
  batch_id?: string | null;
  suggestions: { journal_id: string; booked: string; reason: string }[]; journal_id: string | null; group_journal_ids: string[]; groups: {journal_ids: string[]; reason: string; amount: number}[] };
export type Event = { action: string; actor: string; subject: string; occurred: number; detail: Record<string, unknown> };
export type Preview = { changes: Record<string, number>; profit_change: number; debits: number; credits: number; accounts: {code: string; before: number; change: number; after: number}[] };

export function money(amount: number) {
  if (!Number.isSafeInteger(amount)) return "Amount exceeds display range";
  const whole = new Intl.NumberFormat("en-IN").format(Math.trunc(Math.abs(amount) / 100));
  const fraction = String(Math.abs(amount % 100)).padStart(2, "0");
  return `${amount < 0 ? "−" : ""}₹${whole}.${fraction}`;
}

export type Api = <T>(path: string, options?: RequestInit) => Promise<T>;

export function json(value: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(value) };
}
