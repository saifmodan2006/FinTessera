"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Run } from "./types";
import { json, money } from "./types";
import { Resource, Table } from "./workspace";

type Invoice = { id: string; number: string; party: string; direction: string; remaining: number };
type Credit = {
  id: string; reference: string; party: string; direction: string; credit_kind: "advance" | "credit_note";
  booked: string; amount: number; remaining_minor: number; original_invoice_id?: string | null;
};

export function CreditRegister({ api, version, canPrepare, invoices, review }: {
  api: Api; version: number; canPrepare: boolean; invoices: Invoice[]; review: (run: Run) => void;
}) {
  const [through, setThrough] = useState("");
  return <section className="panel" aria-labelledby="credit-register-title">
    <div className="panel-heading"><h2 id="credit-register-title">Advances and credit notes</h2></div>
    <label className="report-date">Balance through
      <input type="date" value={through} onChange={event => setThrough(event.target.value)} />
    </label>
    <Resource<Credit[]> api={api} path={through ? `/credits?through=${through}` : "/credits"} version={version}>
      {credits => <>
        <Table headings={["Reference", "Counterparty", "Type", "Booked", "Amount", "Available"]}
          rows={credits.map(credit => [
            credit.reference, credit.party,
            `${credit.direction === "purchase" ? "Supplier" : "Customer"} ${credit.credit_kind === "advance" ? "advance" : "credit note"}`,
            credit.booked, money(credit.amount), money(credit.remaining_minor),
          ])} empty="No posted advances or credit notes for this date." />
        {canPrepare && !through && <CreditDraft api={api} invoices={invoices} credits={credits} review={review} />}
      </>}
    </Resource>
  </section>;
}

function CreditDraft({ api, invoices, credits, review }: {
  api: Api; invoices: Invoice[]; credits: Credit[]; review: (run: Run) => void;
}) {
  const [action, setAction] = useState("advance");
  const [creditId, setCreditId] = useState("");
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const availableCredits = credits.filter(credit =>
    credit.remaining_minor > 0 && (action !== "refund" || credit.credit_kind === "advance"));
  const selected = availableCredits.find(credit => credit.id === creditId);
  const eligibleInvoices = action === "apply" ? invoices.filter(invoice =>
    selected && invoice.remaining > 0 && invoice.direction === selected.direction &&
    invoice.party.toLowerCase() === selected.party.toLowerCase() &&
    (!selected.original_invoice_id || selected.original_invoice_id === invoice.id)) : invoices;
  const needsCredit = action === "apply" || action === "refund";
  const needsInvoice = action === "note" || action === "apply";

  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const raw = String(fields.get("amount")).trim();
    if (!/^\d{1,11}(?:\.\d{1,2})?$/.test(raw)) {
      setError("Enter an INR amount with up to two decimal places.");
      return;
    }
    const [whole, fraction = ""] = raw.split(".");
    const amount = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
    const draft = { reference: fields.get("reference"), booked: fields.get("booked"), amount };
    const path = needsCredit ? `/credits/${creditId}/${action}` : action === "note" ? "/credits/notes" : "/credits/advances";
    setWorking(true);
    setError("");
    try {
      review(await api<Run>(path, json({
        ...draft,
        ...(needsInvoice && { invoice_id: fields.get("invoice") }),
        ...(action === "advance" && { party: fields.get("party"), direction: fields.get("direction") }),
      })));
    } catch (issue) { setError((issue as Error).message); }
    finally { setWorking(false); }
  }

  return <details className="upload-panel">
    <summary>Prepare a credit register draft</summary>
    <form onSubmit={prepare}>
      <label>Action<select value={action} onChange={event => {
        setAction(event.target.value); setCreditId(""); setError("");
      }}>
        <option value="advance">Record an advance</option>
        <option value="note">Record a credit note</option>
        <option value="apply">Apply available credit</option>
        <option value="refund">Refund an unused advance</option>
      </select></label>
      {action === "advance" && <>
        <label>Direction<select name="direction"><option value="purchase">Supplier</option>
          <option value="sale">Customer</option></select></label>
        <label>Counterparty<input name="party" required maxLength={80} /></label>
      </>}
      {needsCredit && <label>Available credit<select required value={creditId} onChange={event => setCreditId(event.target.value)}>
        <option value="">Choose a credit</option>
        {availableCredits.map(credit => <option key={credit.id} value={credit.id}>
          {credit.reference} · {credit.party} · {money(credit.remaining_minor)}
        </option>)}
      </select></label>}
      {needsInvoice && <label>Invoice<select key={creditId} name="invoice" required>
        <option value="">Choose an invoice</option>
        {eligibleInvoices.map(invoice => <option key={invoice.id} value={invoice.id}>
          {invoice.number} · {invoice.party} · {money(invoice.remaining)} outstanding
        </option>)}
      </select></label>}
      <label>Reference<input name="reference" required maxLength={80} /></label>
      <label>Credit posting date<input type="date" name="booked" required /></label>
      <label>Credit amount in INR<input name="amount" required inputMode="decimal" /></label>
      {error && <p role="alert" className="notice error">{error}</p>}
      <button className="button primary" disabled={working || (needsCredit && !selected) || (needsInvoice && !eligibleInvoices.length)}>
        {working ? "Preparing draft…" : "Prepare draft"}
      </button>
    </form>
  </details>;
}
