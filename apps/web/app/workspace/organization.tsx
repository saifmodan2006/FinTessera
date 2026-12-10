"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api } from "./types";
import { json } from "./types";
import { Resource, human } from "./workspace";

type Grant = { home: string; company: string; username: string };
type Directory = {
  companies: { id: string; name: string }[];
  members: { home: string; username: string }[];
  grants: Grant[];
  history: { company: string; action: string; subject: string; occurred: number; actor: string }[];
};

export function OrganizationWorkspace({ api }: { api: Api }) {
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  async function change(grant: Grant, enabled: boolean) {
    setBusy(true);
    setError("");
    setFeedback("");
    try {
      await api("/workspace/organization/company-grants", json({...grant, enabled}));
      setRevision(value => value + 1);
      setFeedback(enabled ? "Company read access granted." : "Company read access revoked.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function grant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const [home, username] = String(fields.get("member")).split("/");
    void change({home, username, company: String(fields.get("company"))}, true);
  }
  return <Resource<Directory> api={api} path="/workspace/organization" version={revision}>{directory => {
    const names = new Map(directory.companies.map(row => [row.id, row.name]));
    return <>
      <section className="panel" aria-label="Company read access">
        <h2>Company read access</h2>
        <form className="actions" onSubmit={grant}>
          <label>Member<select name="member" required defaultValue="">
            <option value="">Select a member</option>
            {directory.members.map(row => <option key={row.home + "/" + row.username} value={row.home + "/" + row.username}>
              {row.username} · {names.get(row.home)}
            </option>)}
          </select></label>
          <label>Client company<select name="company" required defaultValue="">
            <option value="">Select a company</option>
            {directory.companies.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
          </select></label>
          <button className="button primary" disabled={busy}>Grant read access</button>
        </form>
        {error && <p role="alert" className="notice error">{error}</p>}
        {feedback && <p role="status" className="notice">{feedback}</p>}
        {directory.grants.length ? <ul className="journal-list">{directory.grants.map(row => <li
          key={row.home + "/" + row.username + "/" + row.company}>
          <span>{row.username} · {names.get(row.home)} → {names.get(row.company)}</span>
          <button type="button" className="button" disabled={busy} onClick={() => void change(row, false)}
            aria-label={`Revoke ${row.username}'s read access to ${names.get(row.company)}`}>Revoke</button>
        </li>)}</ul> : <p className="empty">No cross-company read grants.</p>}
      </section>
      <section className="panel" aria-label="Organization audit history">
        <h2>Audit history</h2>
        <ul className="journal-list">{directory.history.map((row, index) => <li key={index}>
          <span>{human(row.action)} · {names.get(row.company)}<small>{row.subject} · {row.actor}</small></span>
          <time dateTime={new Date(row.occurred * 1000).toISOString()}>{new Date(row.occurred * 1000).toLocaleString()}</time>
        </li>)}</ul>
      </section>
    </>;
  }}</Resource>;
}
