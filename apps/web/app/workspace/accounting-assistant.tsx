"use client";

import { type FormEvent, useState } from "react";
import { Resource } from "./workspace";
import type { Api } from "./types";

type Provider = { id: string; model: string | null };
type Item = { id: string; request: string; status: string };
type Step = { agent: string; purpose: string; tool: string; skill: string; mcp_tool: string };
type Check = { agent: string; elapsed_ms?: number; result: Record<string, unknown> };
type Plan = Item & {
  steps: Step[];
  results?: Check[];
  review?: string[];
  accounting_impact: string;
  approval: string;
  clarification: string | null;
  planning?: { confidence: string; decision: string | null };
  inference: { provider: string; model: string | null; model_calls: number; fallback?: string;
    elapsed_ms?: number; usage: Record<string, number>; original_agents?: string[]; repair?: string };
};

function readable(value: string) {
  return value.replaceAll(/[-_]/g, " ");
}

export function AccountingAssistant({ api }: { api: Api }) {
  const [request, setRequest] = useState("");
  const [provider, setProvider] = useState("deterministic");
  const [consent, setConsent] = useState(false);
  const [plan, setPlan] = useState<Plan>();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  async function update(path: string, options: RequestInit | undefined, status: string) {
    setBusy(status);
    setError("");
    try {
      setPlan(await api<Plan>(path, options));
      if (options) setVersion(value => value + 1);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy("");
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void update("/assistant/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request, provider, synthetic_consent: consent, previous: plan?.id }),
    }, "Planning accounting checks");
  }

  return <>
    <section className="panel">
      <div className="panel-heading"><h2>Accounting assistant</h2></div>
      <form className="assistant-form" onSubmit={submit}>
        <label>What would you like to check?
          <textarea value={request} onChange={event => setRequest(event.target.value)}
            rows={3} maxLength={1000} minLength={3} required
            placeholder="Review outstanding customer payments and the trial balance." />
        </label>
        <div className="actions" aria-label="Example accounting requests">
          <button type="button" className="button" onClick={() => setRequest("Check the trial balance.")}>Trial balance</button>
          <button type="button" className="button" onClick={() => setRequest("Find duplicate bank transactions.")}>Duplicate review</button>
          <button type="button" className="button" onClick={() => setRequest("Show the evidence supporting this financial report.")}>Report evidence</button>
        </div>
        <Resource<Provider[]> api={api} path="/assistant/providers" version={0}>{items =>
          <label>Planning provider
            <select value={provider} onChange={event => { setProvider(event.target.value); setConsent(false); }}>
              {items.map(item => <option key={item.id} value={item.id}>
                {item.model ? [item.id, item.model].join(" · ") : "Deterministic"}
              </option>)}
            </select>
          </label>
        }</Resource>
        {provider !== "deterministic" && <label className="assistant-consent">
          <input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} required />
          Send this synthetic request and the available check names to the selected provider.
        </label>}
        <div><button className="button primary" disabled={!!busy || request.trim().length < 3}>Propose checks</button></div>
      </form>
      {busy && <p role="status">{busy}…</p>}
      {error && <p className="notice error" role="alert">{error}</p>}
    </section>
    {plan && <section className="panel agent-output">
      <div className="panel-heading"><h2>Execution plan</h2><span className="pill">{readable(plan.status)}</span></div>
      <p>{plan.request}</p>
      <p>{plan.accounting_impact}</p>
      <p>Planning via {plan.inference.model ?? readable(plan.inference.provider)}.
        {" "}{plan.inference.model_calls} model calls
        {plan.inference.elapsed_ms !== undefined && " · " + plan.inference.elapsed_ms + " ms"}.
      </p>
      {plan.inference.fallback && <p role="status">Used deterministic planning after {readable(plan.inference.fallback)}.</p>}
      {plan.planning?.confidence === "model_only_requires_review" &&
        <p role="status">Check that these suggested steps address your request before running them.</p>}
      {plan.inference.original_agents && <details>
        <summary>Inspect model tool selection</summary>
        <p>{plan.inference.original_agents.map(readable).join(", ") || "The model selected no checks."}</p>
        {plan.inference.repair && <p>Plan adjusted for {readable(plan.inference.repair)}.</p>}
      </details>}
      {Object.keys(plan.inference.usage).length > 0 && <p>
        {Object.entries(plan.inference.usage).map(([key, value]) => readable(key) + " " + value).join(" · ")}
      </p>}
      {plan.clarification && <p role="status">{plan.clarification}</p>}
      {plan.steps.length > 0 && <ol className="assistant-steps">
        {plan.steps.map(step => <li key={step.agent}>
          <strong>{readable(step.agent)}</strong> · {step.purpose}
          <small>Skill {step.skill} · MCP {step.mcp_tool}</small>
        </li>)}
      </ol>}
      {plan.status === "proposed" && <>
        <p>{plan.approval}</p>
        <button className="button primary" disabled={!!busy} onClick={() =>
          void update("/assistant/runs/" + plan.id + "/execute", {method: "POST"}, "Running authorized checks")
        }>Run approved checks</button>
      </>}
      {plan.review?.length ? <p className="notice" role="status">Review requested for {plan.review.map(readable).join(", ")}.</p> : null}
      {plan.results?.map(check => <details key={check.agent} open={plan.results?.length === 1}>
        <summary>{readable(check.agent)} findings{check.elapsed_ms !== undefined && " · " + check.elapsed_ms + " ms"}</summary>
        <pre>{JSON.stringify(check.result, null, 2)}</pre>
      </details>)}
    </section>}
    <Resource<Item[]> api={api} path="/assistant/runs" version={version}>{items => items.length > 0 &&
      <section className="panel">
        <div className="panel-heading"><h2>Recent requests</h2></div>
        <ul className="assistant-steps">{items.map(item => <li key={item.id}>
          <button className="button" disabled={!!busy} onClick={() =>
            void update("/assistant/runs/" + item.id, undefined, "Loading request")
          }>{item.request}</button> <small>{readable(item.status)}</small>
        </li>)}</ul>
      </section>}
    </Resource>
  </>;
}
