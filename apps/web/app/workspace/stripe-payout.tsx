"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Bank, Journal, WorkspaceIdentity } from "./types";
import { json, money } from "./types";

type Transaction = { id: string; category: string; order_id: string | null;
  gross_minor: number; fee_minor: number; net_minor: number };
type Payout = { payout_id: string; expected_payout_minor: number; status: string; batch_id?: string;
  transactions: Transaction[] };
type Choices = { bank: Bank[]; journals: { id: string; label: string; amount: number }[] };
const route = "/settlements/stripe";

export function StripePayout({ api, identity, refresh }: { api: Api; identity: WorkspaceIdentity; refresh: () => void }) {
  const [csv, setCsv] = useState("");
  const [payout, setPayout] = useState<Payout>();
  const [choices, setChoices] = useState<Choices>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const canConfirm = identity.role === "approver" && !identity.portfolio_view;

  async function submit(event: FormEvent<HTMLFormElement>, confirm: boolean) {
    event.preventDefault();
    const input = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      if (confirm && payout) {
        const transactions = Object.fromEntries(payout.transactions.map(row => [
          row.id, { gross: input.get(row.id), fee: input.get(row.id + "-fee") || null },
        ]));
        const journal_ids = [...new Set(Object.values(transactions).flatMap(row => [row.gross, row.fee]).filter(Boolean))];
        const result = await api<{ id: string; status: string }>(route + "/reconcile", json({
          csv_text: csv, transactions, selection: {
            journal_ids, bank_references: [input.get("bank")], date_window_days: Number(input.get("window")),
            allow_mixed_sign: input.has("mixed"),
          },
        }));
        setPayout({ ...payout, status: result.status, batch_id: result.id });
        refresh();
      } else {
        const report = await api<Payout>(route + "/review", json({ csv_text: csv }));
        if (canConfirm && ["pending", "released"].includes(report.status)) {
          const [bank, journals] = await Promise.all([api<Bank[]>("/bank"), api<Journal[]>("/journals")]);
          setChoices({ bank: bank.filter(row => row.amount === report.expected_payout_minor && !row.batch_id && !row.journal_id),
            journals: journals.map(journal => {
              const amount = journal.lines.filter(line => line.account === "1000").reduce((sum, line) => sum + line.debit - line.credit, 0);
              return { id: journal.id, label: journal.booked + " · " + journal.memo + " · " + money(amount), amount };
            }).filter(journal => journal.amount !== 0) });
        }
        setPayout(report);
      }
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function journalOptions(amount: number) {
    return choices?.journals.filter(journal => Math.sign(journal.amount) === Math.sign(amount))
      .map(journal => <option key={journal.id} value={journal.id}>{journal.label}</option>);
  }

  return <section className="panel commerce-review" aria-labelledby="stripe-payout-heading">
    <div className="panel-heading"><h2 id="stripe-payout-heading">Stripe payout</h2></div>
    <form className="candidate assistant-form actions" onSubmit={event => void submit(event, false)}>
      <label className="csv-field">Itemized Stripe CSV<textarea required rows={4} maxLength={100000} disabled={busy} value={csv}
        onChange={event => { setCsv(event.target.value); setPayout(undefined); setChoices(undefined); setError(""); }} /></label>
      <button className="button" disabled={busy}>{busy && !payout ? "Reviewing…" : "Review payout"}</button>
    </form>
    {error && <p role="alert" className="notice error">{error}</p>}
    {payout && <>
      <p className="notice" role="status">Payout {payout.payout_id} · {money(payout.expected_payout_minor)} · {payout.status.replaceAll("_", " ")}</p>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Stripe payout transactions">
        <table><thead><tr>{["Transaction", "Category", "Order", "Gross", "Fee", "Net"].map(label =>
          <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{payout.transactions.map(row => <tr key={row.id}>
            <th scope="row">{row.id}</th><td>{row.category.replaceAll("_", " ")}</td><td>{row.order_id || "Missing"}</td>
            <td>{money(row.gross_minor)}</td><td>{money(row.fee_minor)}</td><td>{money(row.net_minor)}</td>
          </tr>)}</tbody></table>
      </div>
      {choices && ["pending", "released"].includes(payout.status) && <details className="candidate">
        <summary className="disclosure-summary">Match bank and journal evidence</summary>
        {choices.bank.length ? <form onSubmit={event => void submit(event, true)}>
          <div className="actions">
            <label>Bank payout<select name="bank" required><option value="">Select a bank row</option>
              {choices.bank.map(row => <option key={row.reference} value={row.reference}>{row.booked} · {row.reference}</option>)}</select></label>
            <label>Permitted date span in days<input name="window" type="number" min={0} max={14} defaultValue={3} required /></label>
          </div>
          {payout.transactions.map(row => <div className="actions" key={row.id}>
            <label>Gross journal for {row.id}<select name={row.id} required><option value="">Select a journal</option>
              {journalOptions(row.gross_minor)}</select></label>
            {row.fee_minor !== 0 && <label>Fee journal for {row.id}<select name={row.id + "-fee"} required>
              <option value="">Select a journal</option>{journalOptions(-row.fee_minor)}</select></label>}
          </div>)}
          <label><input type="checkbox" name="mixed" /> Allow receipts and deductions in the same match</label>
          <button className="button primary" disabled={busy}>{busy ? "Checking evidence…" : "Confirm payout match"}</button>
        </form> : <p className="empty">Import an unmatched bank row for {money(payout.expected_payout_minor)} before matching.</p>}
      </details>}
    </>}
  </section>;
}
