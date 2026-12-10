"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource, human } from "./workspace";

const categories = ["missing_document", "duplicate_invoice", "bank", "unallocated_payment", "advance_credit",
  "supplier_statement", "customer_statement", "purchase_matching", "cash_classification", "asset_depreciation",
  "inventory", "foreign_currency", "failed_workflow", "invalid_approval"];
type Case = {id: string; title: string; state: string; severity: string; category: string; version: number;
  assignee: string | null; reviewer: string | null; notes: string; due: string | null; impact_minor: number | null;
  period_start: string; period_end: string; submitted_notes?: string; resolution_notes?: string; correction_run?: string;
  correction_status?: string; sources: {kind: string; reference: string}[];
  history?: {action: string; actor: string; occurred: number; notes?: string}[]};

export function AccountingCases({api, identity}: {api: Api; identity: WorkspaceIdentity}) {
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);
  const [caseId, setCaseId] = useState("");
  const [selections, setSelections] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const preparer = identity.role === "preparer";
  const route = "/accounting-cases";
  async function send(event: FormEvent<HTMLFormElement>, path: string,
                      data: (fields: FormData) => unknown, success: string) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError("");
    setFeedback("");
    try {
      await api(path, json(data(new FormData(form))));
      setSelections({});
      setRevision(value => value + 1);
      setFeedback(success);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="panel" aria-label="Managed accounting exceptions">
    <div className="panel-heading"><h2>Accounting cases</h2></div>
    {feedback && <p className="notice" role="status">{feedback}</p>}
    {error && <p className="notice error" role="alert">{error}</p>}
    <div className="candidate">
      <form className="actions" onSubmit={event => {
        event.preventDefault();
        const params = new URLSearchParams();
        new FormData(event.currentTarget).forEach((value, key) => { if (value) params.set(key, String(value)); });
        setSelections({});
        setQuery(params.toString());
      }}>
        <label>Find cases<input name="q" type="search" maxLength={100} /></label>
        <label>Status<select name="state"><option value="">All statuses</option>
          {["open", "assigned", "awaiting_review", "resolved"].map(value => <option key={value} value={value}>{human(value)}</option>)}
        </select></label>
        <label>Severity<select name="severity"><option value="">All severities</option>
          {["low", "medium", "high", "critical"].map(value => <option key={value} value={value}>{human(value)}</option>)}
        </select></label>
        <button className="button">Filter cases</button>
      </form>
      {preparer && <details><summary className="disclosure-summary">Create accounting case</summary>
        <form className="actions" onSubmit={event => void send(event, route, fields => ({
          title: fields.get("title"), category: fields.get("category"), severity: fields.get("severity"),
          period_start: fields.get("start"), period_end: fields.get("end"), notes: fields.get("notes"),
          impact_minor: fields.get("impact") ? Number(fields.get("impact")) : null,
          sources: [{kind: fields.get("kind"), reference: fields.get("reference")}],
        }), "Accounting case created.")}>
          <label>Case title<input name="title" maxLength={120} required /></label>
          <label>Category<select name="category">{categories.map(value => <option key={value} value={value}>{human(value)}</option>)}</select></label>
          <label>Case severity<select name="severity">{["low", "medium", "high", "critical"].map(value =>
            <option key={value} value={value}>{human(value)}</option>)}</select></label>
          <label>Period start<input type="date" name="start" required /></label><label>Period end<input type="date" name="end" required /></label>
          <label>Financial impact in paise<input type="number" name="impact" /></label>
          <label>Evidence type<select name="kind">{["document", "bank", "journal", "run", "workflow", "asset", "inventory"].map(value =>
            <option key={value} value={value}>{human(value)}</option>)}</select></label>
          <label>Source record reference<input name="reference" maxLength={80} required /></label>
          <label>Finding notes<textarea name="notes" maxLength={800} required /></label>
          <button className="button primary" disabled={busy}>Save case</button>
        </form>
      </details>}
    </div>
    <Resource<Case[]> api={api} path={route + (query ? "?" + query : "")} version={revision}>{rows =>
      rows.length ? <ul className="journal-list">{rows.map(row => <li className="candidate" key={row.id}>
        {preparer && ["open", "assigned"].includes(row.state) && <input type="checkbox"
          aria-label={"Select " + row.title} checked={row.id in selections} onChange={event => {
            const selected = event.target.checked;
            setSelections(prior => {
              const next = {...prior};
              if (selected) next[row.id] = row.version;
              else delete next[row.id];
              return next;
            });
          }} />}
        <button className="button" type="button" onClick={() => setCaseId(row.id)}>{row.title}</button>
        <small>{human(row.severity)} · {human(row.state)}{row.due ? " · Due " + row.due : ""}</small>
      </li>)}</ul> : <p className="empty">No cases match these filters.</p>}</Resource>
    {preparer && Object.keys(selections).length > 0 && <form className="candidate actions"
      onSubmit={event => void send(event, route + "/assign", fields => ({
        cases: Object.entries(selections).map(([id, version]) => ({id, version})),
        assignee: fields.get("assignee"), reviewer: fields.get("reviewer"), due: fields.get("due"),
      }), "Selected cases assigned.")}>
      <label>Assigned accountant<input name="assignee" required /></label>
      <label>Independent approver<input name="reviewer" required /></label>
      <label>Due date<input type="date" name="due" required /></label>
      <button className="button" disabled={busy}>Assign {Object.keys(selections).length} selected</button>
    </form>}
    {caseId && <Resource<Case> key={caseId} api={api} path={route + "/" + caseId} version={revision}>{item => {
      const action = item.state === "assigned" && preparer && item.assignee === identity.user ? "submit"
        : item.state === "awaiting_review" && identity.role === "approver" && item.reviewer === identity.user ? "resolve"
        : item.state === "resolved" && (item.assignee === identity.user || item.reviewer === identity.user) ? "reopen" : "";
      return <div className="candidate">
        <h3>{item.title}</h3><p>{item.notes}</p>
        <p>{item.period_start} to {item.period_end} · {human(item.state)}{item.impact_minor !== null && " · " + money(item.impact_minor)}</p>
        <p>{item.sources.map(source => human(source.kind) + " " + source.reference).join(", ")}</p>
        {item.correction_run && <p>Correction journal workflow {item.correction_run} · {item.correction_status}</p>}
        {item.submitted_notes && <p>{item.submitted_notes}</p>}{item.resolution_notes && <p>{item.resolution_notes}</p>}
        {action && <form className="actions" onSubmit={event => void send(event, route + "/" + caseId + "/" + action,
          fields => ({version: item.version, notes: fields.get("notes"), ...(action === "submit" && {
            correction_run: fields.get("correction") || null,
            documents: String(fields.get("documents") ?? "").split(",").map(value => value.trim()).filter(Boolean),
          })}), "Case history updated.")}>
          <label>Decision notes<textarea name="notes" maxLength={800} required /></label>
          {action === "submit" && <><label>Supporting document IDs<input name="documents" placeholder="Separate IDs with commas" /></label>
            <label>Correction draft ID<input name="correction" maxLength={36} /></label></>}
          <button className="button primary" disabled={busy}>{action === "submit" ? "Send for review" : human(action) + " case"}</button>
        </form>}
        <details><summary className="disclosure-summary">Review history</summary>
          <ul>{item.history?.map((row, index) => <li key={index}>{human(row.action)} · {row.actor}{row.notes && " · " + row.notes}</li>)}</ul>
        </details>
      </div>;
    }}</Resource>}
  </section>;
}
