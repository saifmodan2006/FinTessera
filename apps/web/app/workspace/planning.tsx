"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource } from "./workspace";

type Budget = { slug: string; version: number; title: string; year_start: string; granularity: "monthly" | "annual";
  lines: { account: string; month: number | null; amount_minor: number }[] };
type Variance = { start: string; end: string; accounts: { account: string; name: string; budget_minor: number | null;
  actual_minor: number; variance_minor: number | null; prior_year_actual_minor: number }[] };
type Projection = { as_of: string; through: string; opening_cash_minor: number; projected_closing_cash_minor: number;
  assumptions: { receipt_bps: number; receipt_delay_days: number; supplier_delay_days: number; undated_days: number };
  outside_horizon: { receipts_minor: number; payments_minor: number };
  daily: {date: string; receipts_minor: number; payments_minor: number; projected_cash_minor: number}[] };

export function PlanningWorkspace({ api, identity }: { api: Api; identity: WorkspaceIdentity }) {
  const [revision, setRevision] = useState(0);
  const [budgetPath, setBudgetPath] = useState("");
  const [projectionPath, setProjectionPath] = useState("");
  const [budget, setBudget] = useState("");
  const [editing, setEditing] = useState<Budget>();
  return <>
    <section className="panel" aria-label="Budget planning">
      <h2>Budgets</h2>
      <Resource<Budget[]> api={api} path="/planning/budgets" version={revision}>{plans => {
        const selection = plans.find(item => budget === item.slug + "/" + item.version) ?? plans[0];
        return <>
          {selection ? <form className="actions" onSubmit={event => {
            event.preventDefault();
            const month = new FormData(event.currentTarget).get("month");
            setBudgetPath("/planning/budgets/" + selection.slug + "/" + selection.version + "/variance" +
              (month ? "?" + new URLSearchParams({month: String(month)}) : ""));
          }}>
            <label>Budget version<select value={selection.slug + "/" + selection.version}
              onChange={event => setBudget(event.target.value)}>
              {plans.map(item => <option key={item.slug + "/" + item.version} value={item.slug + "/" + item.version}>
                {item.title} · Version {item.version}
              </option>)}
            </select></label>
            {selection.granularity === "monthly" && <label>Fiscal month<select name="month">
              <option value="">Full budget year</option>
              {Array.from({length: 12}, (_, index) => <option key={index} value={index + 1}>Month {index + 1}</option>)}
            </select></label>}
            <button className="button primary">Compare budget and actuals</button>
            {identity.role === "preparer" && <>
              <button type="button" className="button" onClick={() => setEditing(plans.find(item => item.slug === selection.slug))}>Edit latest version</button>
              <button type="button" className="button" onClick={() => setEditing(undefined)}>New budget</button>
            </>}
          </form> : <p className="empty">No budgets have been saved for this company.</p>}
          {identity.role === "preparer" && <BudgetEditor key={editing?.slug + "/" + editing?.version} api={api}
            current={editing} onSave={() => { setEditing(undefined); setRevision(value => value + 1); }} />}
        </>;
      }}</Resource>
      {budgetPath && <Resource<Variance> key={budgetPath} api={api} path={budgetPath} version={revision}>{report =>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Budget comparison table"><table>
          <caption>Budget comparison from {report.start} to {report.end} in INR</caption>
          <thead><tr><th scope="col">Account</th><th scope="col">Budget</th><th scope="col">Actual</th>
            <th scope="col">Variance</th><th scope="col">Prior year</th></tr></thead>
          <tbody>{report.accounts.map(row => <tr key={row.account}><th scope="row">{row.account} · {row.name}</th>
            <td className="number">{row.budget_minor === null ? "Unbudgeted" : money(row.budget_minor)}</td>
            <td className="number">{money(row.actual_minor)}</td>
            <td className="number">{row.variance_minor === null ? "—" : money(row.variance_minor)}</td>
            <td className="number">{money(row.prior_year_actual_minor)}</td></tr>)}</tbody>
        </table></div>
      }</Resource>}
    </section>
    <section className="panel" aria-label="Cash forecast">
      <h2>Cash forecast</h2>
      <form className="actions" onSubmit={event => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        const query = new URLSearchParams();
        for (const [key, value] of fields) if (value) query.set(key, String(value));
        setProjectionPath("/planning/cash-forecast?" + query);
      }}>
        <label>As-of date<input type="date" name="as_of" required /></label>
        <label>Horizon in days<input type="number" name="horizon_days" min={1} max={180} defaultValue={30} required /></label>
        <label>Scenario<select name="scenario"><option value="base">Base</option><option value="optimistic">Optimistic</option>
          <option value="conservative">Conservative</option></select></label>
        <button className="button primary">Calculate forecast</button>
      </form>
      {projectionPath && <Resource<Projection> key={projectionPath} api={api} path={projectionPath} version={revision}>{report => <>
        <p className="notice">Projected cash on {report.through} is {money(report.projected_closing_cash_minor)}.
          Posted cash on {report.as_of} was {money(report.opening_cash_minor)}.</p>
        <p>Assumes collection of {report.assumptions.receipt_bps / 100}% of open customer invoices.
          Undated invoices use {report.assumptions.undated_days} days from the as-of date.</p>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Projected cash movements table"><table>
          <caption>Modeled invoice cash movements in INR</caption>
          <thead><tr><th scope="col">Date</th><th scope="col">Receipts</th><th scope="col">Payments</th>
            <th scope="col">Projected balance</th></tr></thead>
          <tbody>{report.daily.map(day => <tr key={day.date}><th scope="row">{day.date}</th>
            <td className="number">{money(day.receipts_minor)}</td><td className="number">{money(day.payments_minor)}</td>
            <td className="number">{money(day.projected_cash_minor)}</td></tr>)}</tbody>
        </table></div>
      </>}</Resource>}
    </section>
  </>;
}

function BudgetEditor({ api, current, onSave }: { api: Api; current?: Budget; onSave: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setError("");
    setBusy(true);
    try {
      await api("/planning/budgets/" + encodeURIComponent(String(fields.get("slug"))), { ...json({
        expected_version: current?.version ?? 0,
        definition: { title: fields.get("title"), year_start: fields.get("year_start"),
          granularity: fields.get("granularity"), lines: JSON.parse(String(fields.get("lines"))) },
      }), method: "PUT" });
      form.reset();
      onSave();
    } catch (err) {
      setError(err instanceof SyntaxError ? "Enter valid JSON budget lines." : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <details open={!!current}>
    <summary className="disclosure-summary">{current ? "Save a revised budget" : "Create budget"}</summary>
    <form onSubmit={save}>
      <div className="actions">
        <label>Budget ID<input name="slug" pattern="[a-z0-9\-]+" maxLength={60} required readOnly={!!current} defaultValue={current?.slug} /></label>
        <label>Title<input name="title" required maxLength={120} defaultValue={current?.title} /></label>
        <label>Fiscal year start<input name="year_start" type="date" required defaultValue={current?.year_start} /></label>
        <label>Granularity<select name="granularity" defaultValue={current?.granularity}>
          <option value="annual">Annual</option><option value="monthly">Monthly</option>
        </select></label>
      </div>
      <label>Account budget lines<textarea name="lines" required rows={5}
        defaultValue={JSON.stringify(current?.lines ?? [], null, 2)} /></label>
      <p>Each line uses account and amount_minor. Monthly budgets also use month, starting at 1 for the first fiscal month.</p>
      {error && <p role="alert" className="notice error">{error}</p>}
      <button className="button" disabled={busy}>{busy ? "Saving budget…" : "Save budget version"}</button>
    </form>
  </details>;
}
