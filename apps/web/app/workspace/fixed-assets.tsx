"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource, human } from "./workspace";

type Asset = { id: string; reference: string; name: string; location: string; status: string;
  capitalized_minor: number; accumulated_minor: number; book_value_minor: number;
  journals: { id: string; action: string; booked: string; reversal_id: string | null }[] };
type Register = { assets: Asset[]; status: string;
  controls: { account: string; register_minor: number; ledger_minor: number; difference_minor: number }[] };
type Category = { code: string; name: string };
type Schedule = { depreciation_due_minor: number; projected_schedule: {start: string; end: string; planned_minor: number}[] };
type DraftAction = "capitalize" | "depreciate" | "dispose" | "retire" | "transfer";

const categoryFields = [
  ["code", "Category code"], ["name", "Category name"], ["cost", "Cost account"],
  ["accumulated", "Accumulated depreciation account"], ["depreciation", "Depreciation expense account"],
  ["disposal_loss", "Disposal loss account"], ["disposal_gain", "Disposal gain account"],
] as const;

export function FixedAssets({api, identity}: {api: Api; identity: WorkspaceIdentity}) {
  const [through, setThrough] = useState(new Date().toISOString().slice(0, 10));
  const [selected, setSelected] = useState("");
  const [revision, setRevision] = useState(0);
  const [method, setMethod] = useState("straight_line");
  const [action, setAction] = useState<DraftAction>("capitalize");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const preparer = identity.role === "preparer";

  async function submit(event: FormEvent<HTMLFormElement>, path: string, success: string, transform?: (data: Record<string, FormDataEntryValue>) => unknown) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    setBusy(true);
    setError("");
    setFeedback("");
    try {
      await api(path, json(transform ? transform(fields) : fields));
      if (path === "/assets" && typeof fields.acquired === "string" && fields.acquired > through) setThrough(fields.acquired);
      setFeedback(success);
      setRevision(value => value + 1);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    {error && <p role="alert" className="notice error">{error}</p>}
    {feedback && <p role="status" className="notice">{feedback}</p>}
    {preparer && <section className="panel" aria-label="Fixed asset setup">
      <div className="panel-heading"><h2>Asset setup</h2></div>
      <details className="candidate"><summary className="disclosure-summary">Add a category</summary>
        <form className="actions" onSubmit={event => void submit(event, "/assets/categories", "Asset category saved.")}>
          {categoryFields.map(([name, label], index) => <label key={name}>{label}<input name={name} required
            maxLength={index < 2 ? (index === 0 ? 40 : 120) : 4} pattern={index > 1 ? "[0-9]{4}" : undefined} /></label>)}
          <button className="button" disabled={busy}>Save asset category</button>
        </form>
        <p>Use unused chart codes from 1500 to 1799 for cost and accumulated depreciation.</p>
      </details>
      <details className="candidate"><summary className="disclosure-summary">Register an asset</summary>
        <Resource<Category[]> api={api} path="/assets/categories" version={revision}>{categories => categories.length ?
          <form className="actions" onSubmit={event => void submit(event, "/assets", "Asset registered. Prepare capitalization from the register.", fields => ({
            ...fields, cost_minor: Number(fields.cost_minor), residual_minor: Number(fields.residual_minor),
            life_years: Number(fields.life_years), ...(fields.annual_rate_bps && {annual_rate_bps: Number(fields.annual_rate_bps)}),
          }))}>
            <label>Asset reference<input name="reference" required maxLength={80}/></label>
            <label>Asset name<input name="name" required maxLength={120}/></label>
            <label>Category<select name="category">{categories.map(category => <option key={category.code} value={category.code}>{category.name}</option>)}</select></label>
            <label>Acquired<input type="date" name="acquired" required /></label>
            <label>Available for use<input type="date" name="available" required /></label>
            <label>Cost in paise<input type="number" name="cost_minor" min={1} max={1e12} required /></label>
            <label>Residual value in paise<input type="number" name="residual_minor" min={0} max={1e12} defaultValue={0} required /></label>
            <label>Useful life in years<input type="number" name="life_years" min={1} max={50} defaultValue={5} required /></label>
            <label>Method<select name="method" value={method} onChange={event => setMethod(event.target.value)}>
              <option value="straight_line">Straight line</option><option value="reducing_balance">Reducing balance</option>
            </select></label>
            {method === "reducing_balance" && <label>Annual rate in basis points<input type="number" name="annual_rate_bps" min={1} max={10000} required /></label>}
            <label>Location<input name="location" required maxLength={120}/></label>
            <button className="button primary" disabled={busy}>Register asset</button>
          </form> : <p>Add an asset category first.</p>}</Resource>
      </details>
    </section>}
    <section className="panel" aria-label="Fixed asset register">
      <div className="panel-heading"><h2>Asset register</h2>
        <label>Through date<input type="date" value={through} onChange={event => { if (event.target.value) setThrough(event.target.value); }} /></label>
      </div>
      <Resource<Register> api={api} path={"/assets?through=" + through} version={revision}>{report => <>
        {report.assets.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Dated asset register"><table>
          <thead><tr><th scope="col">Asset</th><th scope="col">Status</th><th scope="col">Cost</th><th scope="col">Depreciation</th><th scope="col">Book value</th><th scope="col">Review</th></tr></thead>
          <tbody>{report.assets.map(asset => <tr key={asset.id}>
            <th scope="row">{asset.name}<br/>{asset.reference}</th><td>{human(asset.status)}</td><td>{money(asset.capitalized_minor)}</td>
            <td>{money(asset.accumulated_minor)}</td><td>{money(asset.book_value_minor)}</td>
            <td><button className="button" type="button" onClick={() => setSelected(asset.id)} aria-label={"Inspect " + asset.reference}>Inspect</button></td>
          </tr>)}</tbody></table></div> : <p className="empty">No assets registered through this date.</p>}
        {report.controls.length > 0 && <details className="candidate"><summary className="disclosure-summary">
          Ledger control balances · {human(report.status)}</summary>
          <ul>{report.controls.map(row => <li key={row.account}>{row.account} · Register {money(row.register_minor)} · Ledger {money(row.ledger_minor)} · Difference {money(row.difference_minor)}</li>)}</ul>
        </details>}
        {report.assets.find(asset => asset.id === selected) && <div className="candidate">
          <h3>{report.assets.find(asset => asset.id === selected)?.name}</h3>
          <Resource<Schedule> api={api} path={"/assets/" + selected + "/schedule?through=" + through} version={revision}>{schedule => <>
            <p>Unposted depreciation through {through} is {money(schedule.depreciation_due_minor)}.</p>
            <details><summary className="disclosure-summary">Projected annual schedule</summary>
              <ul>{schedule.projected_schedule.map(row => <li key={row.start}>{row.start} to {row.end} · {money(row.planned_minor)}</li>)}</ul>
            </details>
          </>}</Resource>
          {preparer && <form className="actions" onSubmit={event => void submit(event,
            "/assets/" + selected + (action === "transfer" ? "/transfers" : "/drafts"),
            action === "transfer" ? "New asset location recorded." : "Journal draft saved for separate review in Approvals.",
            fields => action === "transfer" ? fields : ({
              ...fields, action, ...(fields.proceeds_minor && {proceeds_minor: Number(fields.proceeds_minor)}),
            }))}>
            <label>Asset action<select value={action} onChange={event => setAction(event.target.value as DraftAction)}>
              <option value="capitalize">Capitalization</option><option value="depreciate">Depreciation</option>
              <option value="dispose">Disposal</option><option value="retire">Retirement</option><option value="transfer">Location transfer</option>
            </select></label>
            <label>Reference<input name="reference" required maxLength={80}/></label>
            <label>Effective date<input type="date" name="booked" required /></label>
            {(action === "capitalize" || action === "dispose") && <label>Offset account<input name="offset_account" pattern="[0-9]{4}" required /></label>}
            {action === "dispose" && <label>Proceeds in paise<input name="proceeds_minor" type="number" min={1} max={1e12} required /></label>}
            {action === "transfer" && <label>New location<input name="location" required maxLength={120}/></label>}
            <button type="submit" className="button primary" disabled={busy}>{action === "transfer" ? "Record location transfer" : "Prepare journal draft"}</button>
          </form>}
        </div>}
      </>}</Resource>
    </section>
  </>;
}
