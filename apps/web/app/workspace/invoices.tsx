"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Run, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource, Table } from "./workspace";
import { StatementReview } from "./statement-review";
import { CreditRegister } from "./credit-register";
import { CsvDownload } from "./csv-download";

type InvoiceBalance = {
  id: string; number: string; party: string; direction: "purchase" | "sale";
  booked: string; due?: string; total: number; paid: number; remaining: number;
  fx?: { rate: { currency: string }; original_precision: number };
};

const agingColumns = [
  ["current", "Current"], ["overdue_1_30", "1–30 days"], ["overdue_31_60", "31–60 days"],
  ["overdue_61_90", "61–90 days"], ["overdue_91_plus", "91+ days"],
  ["unknown_due", "No due date"], ["outstanding_minor", "Outstanding"],
] as const;
type AgingAmounts = Record<(typeof agingColumns)[number][0], number>;
type Aging = AgingAmounts & { parties: (AgingAmounts & { party: string })[] };

export function Invoices({ api, identity, version, review }: {
  api: Api; identity: WorkspaceIdentity; version: number; review: (run: Run) => void;
}) {
  const [direction, setDirection] = useState("all");
  const [invoice, setInvoice] = useState<InvoiceBalance>();
  const [agingDate, setAgingDate] = useState("");
  const [paymentUnit, setPaymentUnit] = useState("foreign");
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!invoice) return;
    const values = new FormData(event.currentTarget);
    const raw = String(values.get("total")).trim();
    const foreign = paymentUnit === "foreign" ? invoice.fx : undefined;
    if (!foreign && !/^\d{1,11}(?:\.\d{1,2})?$/.test(raw)) {
      setError("Enter an INR amount with up to two decimal places.");
      return;
    }
    const [whole, fraction = ""] = raw.split(".");
    const amount = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
    setError("");
    setWorking(true);
    try {
      const payment = { invoice_id: invoice.id, reference: values.get("reference"), booked: values.get("booked") };
      review(await api<Run>(foreign ? "/fx/settlements" : "/payments", json(foreign
        ? { ...payment, currency: foreign.rate.currency, amount: raw } : { ...payment, amount })));
    } catch (issue) { setError((issue as Error).message); }
    finally { setWorking(false); }
  }

  return <>
    <label className="report-date">Invoice type
      <select value={direction} onChange={event => { setDirection(event.target.value); setInvoice(undefined); }}>
        <option value="all">All posted invoices</option><option value="purchase">Payables</option><option value="sale">Receivables</option>
      </select>
    </label>
    {direction !== "all" && <section className="panel invoice-aging" aria-labelledby="invoice-aging-title">
      <div className="panel-heading"><h2 id="invoice-aging-title">{direction === "purchase" ? "Payable aging" : "Receivable aging"}</h2></div>
      <label className="report-date">Aging date<input type="date" value={agingDate} onChange={event => setAgingDate(event.target.value)} /></label>
      {agingDate && <CsvDownload api={api} path={`/reports/aging.csv?${new URLSearchParams({ direction, as_of: agingDate })}`}
        filename={`${direction}-aging-${agingDate}.csv`} label="Download aging CSV" />}
      {agingDate && <Resource<Aging> key={`${direction}-${agingDate}-${version}`} api={api} version={version}
        path={`/invoices/aging?${new URLSearchParams({ direction, as_of: agingDate })}`}>
        {report => <>
          <p className="net"><span>Total outstanding</span><strong>{money(report.outstanding_minor)}</strong></p>
          <Table headings={["Counterparty", ...agingColumns.map(([, label]) => label)]}
          rows={report.parties.length ? [
            [<strong key="total">Total</strong>, ...agingColumns.map(([key]) => money(report[key]))],
            ...report.parties.map(party => [party.party, ...agingColumns.map(([key]) => money(party[key]))]),
          ] : []} empty="No outstanding invoices on the selected date." />
        </>}
      </Resource>}
    </section>}
    {invoice && <section className="panel upload-panel"><form onSubmit={prepare}>
      <h2>Allocate a payment</h2>
      <p>{invoice.number} · {invoice.party} · {money(invoice.remaining)} remaining</p>
      <label>Payment reference<input name="reference" required maxLength={80} /></label>
      <label>Posting date<input name="booked" type="date" min={invoice.booked} required /></label>
      {invoice.fx && <label>Payment currency<select value={paymentUnit} onChange={event => setPaymentUnit(event.target.value)}>
        <option value="foreign">{invoice.fx.rate.currency}</option><option value="base">INR</option>
      </select></label>}
      <label>Amount in {invoice.fx && paymentUnit === "foreign" ? invoice.fx.rate.currency : "INR"}<input name="total" inputMode="decimal" required /></label>
      {error && <p role="alert" className="notice error">{error}</p>}
      <div className="actions"><button className="button primary" disabled={working}>Prepare allocation draft</button>
        <button type="button" className="button" onClick={() => setInvoice(undefined)}>Close</button></div>
    </form></section>}
    <Resource<InvoiceBalance[]> api={api} path="/invoices" version={version}>{items => <>
    <section className="panel">
      <div className="panel-heading"><h2>Posted invoices</h2></div>
        <Table headings={["Invoice", "Counterparty", "Type", "Due date", "Total", "Applied", "Outstanding", "Action"]}
          rows={items.filter(item => direction === "all" || item.direction === direction).map(item => [
            item.number, item.party, item.direction === "purchase" ? "Payable" : "Receivable",
            item.due ?? "—", money(item.total), money(item.paid), money(item.remaining),
            identity.role === "preparer" && item.remaining > 0
              ? <button className="button" type="button" key={item.id} onClick={() => {
                setError(""); setPaymentUnit("foreign"); setInvoice(item);
              }}>Allocate payment</button>
              : "—"
          ])} empty="No posted invoices match the selected type." />
    </section>
    <CreditRegister api={api} version={version} canPrepare={identity.role === "preparer"}
      invoices={items.filter(item => !item.fx)} review={review} />
    </>}</Resource>
    <StatementReview api={api} />
  </>;
}
