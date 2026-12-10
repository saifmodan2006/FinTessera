"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Journal, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource } from "./workspace";

const ACTIVITIES = { operating: "Operating", investing: "Investing", financing: "Financing",
  internal_transfer: "Internal transfer" } as const;
type JournalEvidence = { journal_id: string; booked: string; amount_minor: number; verification_path: string };
type Statement = {
  status: "reconciled" | "needs_review"; opening_cash_minor: number; closing_cash_minor: number; net_movement_minor: number;
  unclassified_minor: number; policy_version: number; start: string; end: string;
  activity_minor: Record<"operating" | "investing" | "financing", number>;
  opening_evidence: JournalEvidence[];
  movements: (JournalEvidence & { activity: keyof typeof ACTIVITIES; transfer_minor?: number })[];
  exceptions: (JournalEvidence & { reason: string })[];
};
type Rules = { cash_accounts: string[]; account_activity: Record<string, string>; journal_activity: Record<string, string> };
type Policy = { version: number; rules: Rules };

export function CashFlowWorkspace({ api, identity }: { api: Api; identity: WorkspaceIdentity }) {
  const [revision, setRevision] = useState(0);
  const [period, setPeriod] = useState<{ start: string; end: string; policy_version: string }>();
  const [evidence, setEvidence] = useState<JournalEvidence>();
  return <>
    <section className="panel" aria-label="Cash flow report settings">
      <Resource<Policy[]> api={api} path="/reports/cash-flow/policies" version={revision}>{policies => <>
        {policies.length ? <form className="actions" onSubmit={event => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          setEvidence(undefined);
          setPeriod({start: String(fields.get("start")), end: String(fields.get("end")),
            policy_version: String(fields.get("policy_version"))});
        }}>
          <label>Start date<input name="start" type="date" required /></label>
          <label>End date<input name="end" type="date" required /></label>
          <label>Classification policy<select name="policy_version">
            {policies.map(policy => <option key={policy.version} value={policy.version}>Version {policy.version}</option>)}
          </select></label>
          <button className="button primary">Run cash flow report</button>
        </form> : <p className="empty">Set a cash flow policy to identify the company's cash accounts and activities.</p>}
        {identity.role === "preparer" && <PolicyEditor key={policies[0]?.version ?? 0} api={api} current={policies[0]}
          saved={() => setRevision(value => value + 1)} />}
      </>}</Resource>
    </section>
    {period && <Resource<Statement> key={new URLSearchParams(period).toString()} api={api}
      path={"/reports/cash-flow?" + new URLSearchParams(period)} version={revision}>{row => <>
      <section className="panel" aria-label="Direct-method cash flow statement">
        <div className="panel-heading"><div><h2>Direct-method statement</h2>
          <p>{row.start} to {row.end} · Policy version {row.policy_version}</p>
        </div><span className="pill">{row.status === "reconciled" ? "Reconciled" : "Needs review"}</span></div>
        <table><thead><tr><th scope="col">Cash flow</th><th scope="col" className="number">INR</th></tr></thead>
          <tbody>{[
            ["Opening cash", row.opening_cash_minor], ["Operating", row.activity_minor.operating],
            ["Investing", row.activity_minor.investing], ["Financing", row.activity_minor.financing],
            ["Unclassified", row.unclassified_minor], ["Net cash movement", row.net_movement_minor],
            ["Closing cash", row.closing_cash_minor],
          ].map(([name, value]) => <tr key={name}><th scope="row">{name}</th><td className="number">{money(Number(value))}</td></tr>)}</tbody>
        </table>
      </section>
      <section className="panel" aria-label="Cash flow journal evidence">
        <h2>Journal evidence</h2>
        <details open={row.exceptions.length > 0}>
          <summary className="disclosure-summary">Classification exceptions ({row.exceptions.length})</summary>
          <EvidenceList items={row.exceptions.map(item => ({...item, label:
            item.reason === "mixed_cash_movements" ? "Mixed cash movements" : "Unmapped or mixed counter-accounts"}))} inspect={setEvidence} />
        </details>
        <details><summary className="disclosure-summary">Period movements ({row.movements.length})</summary>
          <EvidenceList items={row.movements.map(item => ({...item, label: ACTIVITIES[item.activity]}))} inspect={setEvidence} />
        </details>
        <details><summary className="disclosure-summary">Opening balance ({row.opening_evidence.length})</summary>
          <EvidenceList items={row.opening_evidence.map(item => ({...item, label: "Opening contribution"}))} inspect={setEvidence} />
        </details>
        {evidence && <Resource<{ status: string; journal: Journal }> key={evidence.journal_id} api={api}
          path={evidence.verification_path} version={revision}>{result => <div className="notice">
          <strong>{result.journal.memo}</strong> · {result.journal.booked} · {result.status}
          <ul>{result.journal.lines.map((line, index) => <li key={index}>{line.account} · Debit {money(line.debit)} · Credit {money(line.credit)}</li>)}</ul>
        </div>}</Resource>}
      </section>
    </>}</Resource>}
  </>;
}

function EvidenceList({ items, inspect }: {
  items: (JournalEvidence & { label: string })[]; inspect: (entry: JournalEvidence) => void;
}) {
  return items.length ? <ul className="journal-list">{items.map(item => <li key={item.journal_id}>
    <div><strong>{item.label}</strong><small>{item.booked} · {money(item.amount_minor)}</small></div>
    <button type="button" className="button" onClick={() => inspect(item)} aria-label={"Inspect journal " + item.journal_id}>
      Inspect journal
    </button>
  </li>)}</ul> : <p className="empty">No journals in this group.</p>;
}

function PolicyEditor({ api, current, saved }: { api: Api; current?: Policy; saved: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const fields = new FormData(event.currentTarget);
      await api("/reports/cash-flow/policies", { ...json({
        expected_version: current?.version ?? 0,
        rules: {
          cash_accounts: String(fields.get("cash")).split(",").map(code => code.trim()),
          account_activity: JSON.parse(String(fields.get("accounts"))),
          journal_activity: JSON.parse(String(fields.get("journals"))),
        },
      }), method: "PUT" });
      saved();
    } catch (err) {
      setError(err instanceof SyntaxError ? "Enter valid JSON classification objects." : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <details>
    <summary className="disclosure-summary">{current ? "Create a policy version" : "Create cash flow policy"}</summary>
    <form onSubmit={save} className="stack">
      <label>Cash account codes<input name="cash" required placeholder="1000, 1020"
        defaultValue={current?.rules.cash_accounts.join(", ")} /></label>
      <label>Account classifications<textarea name="accounts" rows={4} required
        defaultValue={JSON.stringify(current?.rules.account_activity ?? {}, null, 2)} /></label>
      <label>Journal classifications<textarea name="journals" rows={3} required
        defaultValue={JSON.stringify(current?.rules.journal_activity ?? {}, null, 2)} /></label>
      <p className="muted">Use account codes or original journal IDs as JSON keys. Set each activity to operating, investing or financing.</p>
      {error && <p className="notice error" role="alert">{error}</p>}
      <button type="submit" className="button" disabled={busy}>{busy ? "Saving policy…" : "Save policy version"}</button>
    </form>
  </details>;
}
