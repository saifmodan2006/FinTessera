"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Run, WorkspaceIdentity } from "./types";
import { json, money } from "./types";

type Quote = { base_minor: number; rate: { inr_per_unit: string; source: string } };

const codes = ["USD", "EUR", "GBP", "JPY", "BHD"];

export function ForeignInvoices({ api, identity, review }: {
  api: Api; identity: WorkspaceIdentity; review: (run: Run) => void;
}) {
  const [quote, setQuote] = useState<Quote>();
  const [approvedFields, setApprovedFields] = useState<Record<string, FormDataEntryValue>>();
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [working, setWorking] = useState(false);
  const canRecord = identity.role === "approver";
  const canPrepare = identity.role === "preparer";

  async function perform(work: () => Promise<void>) {
    setWorking(true);
    setError("");
    setStatus("");
    try { await work(); }
    catch (issue) { setError((issue as Error).message); }
    finally { setWorking(false); }
  }

  function quoteInvoice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuote(undefined);
    setApprovedFields(undefined);
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    if (!fields.due) delete fields.due;
    void perform(async () => {
      const result = await api<Quote>("/fx/quote", json({
        booked: fields.booked, currency: fields.currency, amount: fields.amount,
      }));
      setQuote(result);
      setApprovedFields(fields);
    });
  }

  return <>
    {error && <p role="alert" className="notice error">{error}</p>}
    {status && <p role="status" className="notice">{status}</p>}
    {canRecord && <section className="panel upload-panel"><form onSubmit={event => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(event.currentTarget));
      void perform(async () => {
        await api("/fx/rates", json(data));
        setStatus("The dated exchange rate is available for invoice review.");
      });
    }}>
      <h2>Record a dated exchange rate</h2>
      <label>Rate date<input name="booked" type="date" required /></label>
      <label htmlFor="rate-currency">Foreign currency</label><select id="rate-currency" name="currency">{codes.map(code => <option key={code}>{code}</option>)}</select>
      <label>INR per foreign unit<input name="inr_per_unit" inputMode="decimal" maxLength={17} required /></label>
      <label>Rate source<input name="source" maxLength={160} required /></label>
      <button className="button primary" disabled={working}>Save rate</button>
    </form></section>}
    <section className="panel upload-panel"><form onSubmit={quoteInvoice} onChange={() => {
      setQuote(undefined);
      setApprovedFields(undefined);
    }}>
      <h2>Quote a foreign currency invoice</h2>
      {canPrepare && <>
        <label>Invoice direction<select name="direction"><option value="purchase">Purchase</option><option value="sale">Sale</option></select></label>
        <label>Invoice number<input name="number" maxLength={80} required /></label>
        <label>Counterparty<input name="party" maxLength={80} required /></label>
        <label>Due date (optional)<input name="due" type="date" /></label>
      </>}
      <label>Invoice date<input name="booked" type="date" required /></label>
      <label htmlFor="invoice-currency">Invoice currency</label><select id="invoice-currency" name="currency">{codes.map(code => <option key={code}>{code}</option>)}</select>
      <label>Foreign invoice total<input name="amount" inputMode="decimal" maxLength={15} required /></label>
      <button className="button" disabled={working}>Calculate INR equivalent</button>
      {quote && <p className="notice" role="status">{money(quote.base_minor)} at {quote.rate.inr_per_unit} INR per unit. Source {quote.rate.source}.</p>}
      {quote && canPrepare && approvedFields && <button type="button" className="button primary" disabled={working}
        onClick={() => perform(async () => review(await api<Run>("/fx/invoices", json(approvedFields))))}>Prepare foreign invoice draft</button>}
    </form></section>
  </>;
}
