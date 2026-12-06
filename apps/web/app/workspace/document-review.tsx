"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { Resource } from "./workspace";
import type { Api, Run } from "./types";
import { json } from "./types";

type Observation = {
  value: string | null;
  confidence: string;
  sources: { page: number; line: number; text: string; method: string }[];
};
export type IntakeReview = {
  id: string;
  sha256: string;
  media: string;
  created: number;
  run_id: string | null;
  fields: Record<string, Observation>;
  notes: string[];
  pages: { page: number; method: string }[];
};

const fields = [
  ["number", "Invoice number"], ["booked", "Invoice date"], ["supplier", "Supplier"],
  ["customer", "Customer"], ["supplier_gstin", "Supplier GSTIN"], ["customer_gstin", "Customer GSTIN"],
  ["currency", "Currency"], ["subtotal", "Taxable amount"], ["tax", "Tax total"], ["total", "Invoice total"],
];

export function DocumentQueue({ api, version, open }: {
  api: Api; version: number; open: (review: IntakeReview) => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function choose(id: string) {
    setBusy(true);
    setError("");
    try { open(await api<IntakeReview>("/documents/reviews/" + id)); }
    catch (issue) { setError((issue as Error).message); }
    finally { setBusy(false); }
  }
  return <Resource<Pick<IntakeReview, "id" | "media" | "created" | "run_id">[]> api={api} path="/documents/reviews" version={version}>
    {items => items.length ? <section className="panel">
      <div className="panel-heading"><h2>Document review queue</h2></div>
      {error && <p className="notice error" role="alert">{error}</p>}
      <ul className="document-queue">{items.map(item => <li key={item.id}>
        <span><strong>{item.media}</strong> · {item.id.slice(0, 8)} · {item.run_id ? "Draft prepared" : "Needs review"}</span>
        <button className="button" type="button" disabled={busy} onClick={() => choose(item.id)}>Open review</button>
      </li>)}</ul>
    </section> : null}
  </Resource>;
}

export function ReviewExtract({ data, api, canPrepare, close, done }: {
  data: IntakeReview; api: Api; canPrepare: boolean; close: () => void; done: (run: Run) => void;
}) {
  const [direction, setDirection] = useState("");
  const [party, setParty] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const value = (key: string) => data.fields[key]?.value ?? "";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    if (!form.get("due")) form.delete("due");
    try {
      done(await api<Run>("/documents/reviews/" + data.id + "/prepare", json(Object.fromEntries(form))));
    } catch (issue) { setError((issue as Error).message); }
    finally { setBusy(false); }
  }
  return <section className="panel">
    <div className="panel-heading"><h2>Review invoice extraction</h2>
      <button type="button" className="button" onClick={close}>Close review</button></div>
    <div className="document-split">
      <div className="document-evidence">
        <h3>Source excerpts</h3>
        <p>{data.pages.length} page{data.pages.length === 1 ? "" : "s"} · {data.media}</p>
        {data.notes.map(note => <p className="notice" key={note}>{note}</p>)}
        {fields.map(([key, label]) => {
          const observation = data.fields[key];
          return <details key={key} open={key === "total" || key === "number"}>
            <summary><strong>{label}</strong> · {observation.value ?? "Needs review"}</summary>
            {observation.sources.length ? <ul>{observation.sources.map((item, index) =>
              <li key={index}>Page {item.page}, line {item.line} ({item.method})<br />{item.text}</li>)}
            </ul> : <p>No source label was found.</p>}
          </details>;
        })}
      </div>
      {canPrepare && !data.run_id && <form onSubmit={submit} className="document-form">
        <h3>Confirm journal inputs</h3>
        <p>Check each value against the original. This step prepares a draft for separate approval.</p>
        <label>Invoice direction<select name="direction" required value={direction} onChange={event => {
          const choice = event.target.value;
          setDirection(choice);
          setParty(value(choice === "purchase" ? "supplier" : "customer"));
        }}><option value="">Select direction</option><option value="purchase">Purchase</option><option value="sale">Sale</option></select></label>
        <label>Counterparty<input name="party" value={party} required maxLength={80} onChange={event => setParty(event.target.value)} /></label>
        <label>Invoice number<input name="number" defaultValue={value("number")} required maxLength={80} /></label>
        <label>Invoice date<input name="booked" type="date" defaultValue={value("booked")} required /></label>
        <label>Due date (optional)<input name="due" type="date" /></label>
        <label>Invoice total<input name="total" defaultValue={value("total")} inputMode="decimal" required /></label>
        <label>Currency<input name="currency" defaultValue={value("currency")} placeholder="INR" maxLength={3} required /></label>
        {error && <p className="notice error" role="alert">{error}</p>}
        <button className="button primary" disabled={busy}>{busy ? "Preparing…" : "Prepare reviewed draft"}</button>
      </form>}
      {data.run_id && <p>Draft prepared. Open it from Invoice drafts and postings.</p>}
    </div>
  </section>;
}
