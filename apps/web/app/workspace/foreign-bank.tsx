"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource } from "./workspace";

type Quote = {original_minor: number; original_precision: number; base_minor: number;
  rate: {currency: string; inr_per_unit: string; source: string}};
type Bank = Quote & {reference: string; booked: string; batch_id: string | null};
type Cash = Quote & {journal_id: string; booked: string};
type Review = {bank_rows: Bank[]; available_journals: Cash[]; truncated: boolean};
type Comparison = {mixed_sign: boolean; date_span_days: number; date_window_days: number; allow_mixed_sign: boolean;
  foreign: {currency: string; minor_unit_digits: number; residual_original_minor: number; residual_inr_minor: number; confirmable: boolean}};

function original(units: number, digits: number, currency: string) {
  return currency + " " + (units / 10 ** digits).toFixed(digits);
}

export function ForeignBank({api, identity}: {api: Api; identity: WorkspaceIdentity}) {
  const today = new Date().toISOString().slice(0, 10);
  const [range, setRange] = useState({start: today.slice(0, 7) + "-01", end: today});
  const [selectedBank, setSelectedBank] = useState<string[]>([]);
  const [selectedCash, setSelectedCash] = useState<string[]>([]);
  const [mixed, setMixed] = useState(false);
  const [preview, setPreview] = useState<Comparison>();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const preparer = identity.role === "preparer";
  const approver = identity.role === "approver";
  const route = "/bank/foreign";
  const selection = {bank_references: selectedBank, journal_ids: selectedCash, allow_mixed_sign: mixed};
  function changed() { setPreview(undefined); }
  function toggle(entries: string[], value: string) {
    changed();
    return entries.includes(value) ? entries.filter(item => item !== value) : [...entries, value];
  }
  async function act(operation: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try { await operation(); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function importRows(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    await act(async () => {
      const rows = JSON.parse(String(fields.get("statement")));
      const result = await api<{inserted: number; duplicates: number}>(route + "/import", json({rows}));
      setRevision(value => value + 1);
      setMessage(`${result.inserted} rows imported. ${result.duplicates} already in the statement.`);
    });
  }
  return <>
    {error && <p className="notice error" role="alert">{error}</p>}
    {message && <p className="notice" role="status">{message}</p>}
    {preparer && <section className="panel" aria-label="Foreign statement setup">
      <div className="panel-heading"><h2>Foreign statement setup</h2></div>
      <details className="candidate"><summary className="disclosure-summary">Import normalized foreign rows</summary>
        <form onSubmit={importRows}>
          <label>Statement rows JSON<textarea name="statement" rows={6} required placeholder={'[{"reference":"STMT-1","booked":"2026-07-09","currency":"USD","direction":"credit","amount":"39.00"}]'} /></label>
          <p>Each row uses the approved exchange rate for its booking date.</p>
          <button className="button primary" disabled={busy}>Import statement</button>
        </form>
      </details>
      <details className="candidate"><summary className="disclosure-summary">Prepare a bank fee or refund</summary>
        <form className="actions" onSubmit={event => {
          event.preventDefault();
          const data = Object.fromEntries(new FormData(event.currentTarget));
          void act(async () => {
            await api(route + "/journal-drafts", json(data));
            setMessage("Journal draft saved for independent approval.");
          });
        }}>
          <label>Action<select name="action"><option value="fee">Bank fee</option><option value="supplier_refund">Supplier refund</option>
            <option value="customer_refund">Customer refund</option></select></label>
          <label>Booked date<input type="date" name="booked" required /></label>
          <label>Currency<select name="currency">{["USD", "EUR", "GBP", "JPY", "BHD"].map(unit =>
            <option key={unit}>{unit}</option>)}</select></label>
          <label>Original amount<input name="amount" inputMode="decimal" required /></label>
          <label>Counterpart account<input name="counterpart" pattern="[0-9]{4}" required /></label>
          <label>Source reference<input name="reference" maxLength={80} required /></label>
          <button className="button" disabled={busy}>Prepare journal draft</button>
        </form>
      </details>
    </section>}
    <section className="panel" aria-label="Foreign bank reconciliation">
      <div className="panel-heading"><h2>Reconcile converted balances</h2></div>
      <form className="candidate actions" onSubmit={event => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        setRange({start: String(fields.get("start")), end: String(fields.get("end"))});
        setSelectedBank([]);
        setSelectedCash([]);
        changed();
      }}>
        <label>Start date<input type="date" name="start" defaultValue={range.start} required /></label>
        <label>End date<input type="date" name="end" defaultValue={range.end} required /></label>
        <button className="button">Show foreign activity</button>
      </form>
      <Resource<Review> api={api} path={route + "?" + new URLSearchParams(range)} version={revision}>{data => <>
        {data.truncated && <p className="notice">Narrow the dates to review all rows.</p>}
        <div className="candidate">
          <h3>Statement rows</h3>
          {data.bank_rows.length ? <ul className="journal-list">{data.bank_rows.map(row => <li key={row.reference}>
            <label>{!row.batch_id && <input type="checkbox" checked={selectedBank.includes(row.reference)}
              disabled={busy || (selectedBank.length >= 3 && !selectedBank.includes(row.reference))}
              onChange={() => setSelectedBank(toggle(selectedBank, row.reference))} />} {row.reference} · {row.booked} ·
              {" "}{original(row.original_minor, row.original_precision, row.rate.currency)} · {money(row.base_minor)}
            </label>
            <small>Rate {row.rate.inr_per_unit} INR · {row.rate.source}{row.batch_id && " · Matched"}</small>
          </li>)}</ul> : <p>No foreign statement rows in these dates.</p>}
          <h3>Available posted journals</h3>
          {data.available_journals.length ? <ul className="journal-list">{data.available_journals.map(row => <li key={row.journal_id}>
            <label><input type="checkbox" checked={selectedCash.includes(row.journal_id)}
              disabled={busy || (selectedCash.length >= 3 && !selectedCash.includes(row.journal_id))}
              onChange={() => setSelectedCash(toggle(selectedCash, row.journal_id))} /> {row.booked} ·
              {" "}{original(row.original_minor, row.original_precision, row.rate.currency)} · {money(row.base_minor)}</label>
            <small>{row.journal_id}</small>
          </li>)}</ul> : <p>No available foreign cash journals in these dates.</p>}
        </div>
        {approver && [...new Set(data.bank_rows.flatMap(row => row.batch_id ? [row.batch_id] : []))].map(batch =>
          <form className="candidate actions" key={batch} onSubmit={event => {
            event.preventDefault();
            const reason = String(new FormData(event.currentTarget).get("reason"));
            void act(async () => {
              await api("/bank/match-batches/" + batch + "/release", json({reason}));
              setRevision(value => value + 1);
              setMessage("Match released.");
            });
          }}><label>Release reason for {batch}<input name="reason" required maxLength={80} /></label>
            <button className="button" disabled={busy}>Release match</button>
          </form>)}
      </>}</Resource>
      {!identity.portfolio_view && <div className="candidate actions">
        <label><input type="checkbox" disabled={busy} checked={mixed}
          onChange={event => { setMixed(event.target.checked); changed(); }} /> Allow mixed receipts and charges</label>
        <button className="button" disabled={busy || !selectedBank.length || !selectedCash.length}
          onClick={() => void act(async () => setPreview(await api<Comparison>(route + "/match-preview", json(selection))))}>Compare selected items</button>
        {preview && <p>Original residual {original(preview.foreign.residual_original_minor, preview.foreign.minor_unit_digits, preview.foreign.currency)}
          {" · "}INR residual {money(preview.foreign.residual_inr_minor)}</p>}
        {approver && preview?.foreign.confirmable && preview.date_span_days <= preview.date_window_days && (!preview.mixed_sign || mixed) &&
          <button className="button primary" disabled={busy} onClick={() => void act(async () => {
            await api(route + "/match-batches", json(selection));
            setSelectedBank([]);
            setSelectedCash([]);
            changed();
            setRevision(value => value + 1);
            setMessage("Foreign reconciliation confirmed.");
          })}>Confirm foreign match</button>}
      </div>}
    </section>
  </>;
}
