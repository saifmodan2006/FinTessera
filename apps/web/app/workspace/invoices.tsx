"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Run, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource, Table } from "./workspace";

type InvoiceBalance = {
  id: string; number: string; party: string; direction: "purchase" | "sale";
  booked: string; total: number; paid: number; remaining: number;
};

export function Invoices({ api, identity, version, review }: {
  api: Api; identity: WorkspaceIdentity; version: number; review: (run: Run) => void;
}) {
  const [direction, setDirection] = useState("all");
  const [invoice, setInvoice] = useState<InvoiceBalance>();
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!invoice) return;
    const values = new FormData(event.currentTarget);
    const raw = String(values.get("total")).trim();
    if (!/^\d{1,11}(?:\.\d{1,2})?$/.test(raw)) {
      setError("Enter an INR amount with up to two decimal places.");
      return;
    }
    const [whole, fraction = ""] = raw.split(".");
    const amount = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
    setError("");
    setWorking(true);
    try {
      review(await api<Run>("/payments", json({
        invoice_id: invoice.id, reference: values.get("reference"), booked: values.get("booked"), amount,
      })));
    } catch (issue) { setError((issue as Error).message); }
    finally { setWorking(false); }
  }

  return <>
    <label className="report-date">Invoice type
      <select value={direction} onChange={event => { setDirection(event.target.value); setInvoice(undefined); }}>
        <option value="all">All posted invoices</option><option value="purchase">Payables</option><option value="sale">Receivables</option>
      </select>
    </label>
    {invoice && <section className="panel upload-panel"><form onSubmit={prepare}>
      <h2>Allocate a payment</h2>
      <p>{invoice.number} · {invoice.party} · {money(invoice.remaining)} remaining</p>
      <label>Payment reference<input name="reference" required maxLength={80} /></label>
      <label>Posting date<input name="booked" type="date" min={invoice.booked} required /></label>
      <label>Amount in INR<input name="total" inputMode="decimal" required /></label>
      {error && <p role="alert" className="notice error">{error}</p>}
      <div className="actions"><button className="button primary" disabled={working}>Prepare allocation draft</button>
        <button type="button" className="button" onClick={() => setInvoice(undefined)}>Close</button></div>
    </form></section>}
    <section className="panel">
      <div className="panel-heading"><h2>Posted invoices</h2></div>
      <Resource<InvoiceBalance[]> api={api} path="/invoices" version={version}>{items =>
        <Table headings={["Invoice", "Counterparty", "Type", "Total", "Paid", "Outstanding", "Action"]}
          rows={items.filter(item => direction === "all" || item.direction === direction).map(item => [
            item.number, item.party, item.direction === "purchase" ? "Payable" : "Receivable",
            money(item.total), money(item.paid), money(item.remaining),
            identity.role === "preparer" && item.remaining > 0
              ? <button className="button" type="button" key={item.id} onClick={() => { setError(""); setInvoice(item); }}>Allocate payment</button>
              : "—"
          ])} empty="No posted invoices match the selected type." />}</Resource>
    </section>
  </>;
}
