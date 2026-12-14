"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Activity, ArrowDownToLine, ArrowRight, BookOpen, Check, ChevronRight, CircleHelp, FileText,
  GitCompareArrows, LayoutGrid, ListChecks, LogOut, ShieldCheck, Upload, Wallet, Workflow, Cable, Receipt, Menu } from "lucide-react";
import type { Api, Bank, Event, Journal, Overview, Portfolio, Run, Totals, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { CommandMenu } from "./command-menu";
import { ForeignInvoices } from "./foreign-invoices";
import { ExceptionInbox } from "./exception-inbox";
import { AccountingCases } from "./accounting-cases";
import { ForeignBank } from "./foreign-bank";
import { FirmTasks } from "./firm-tasks";
import { DriveCollection } from "./drive-collection";
import { StripePayout } from "./stripe-payout";
import { ShopifyReview } from "./shopify-review";
import { WorkflowBuilder } from "./workflow-builder";
import { Invoices } from "./invoices";
import { GstComparison } from "./gst-ui";
import { Agents, Integrations } from "./developer-ui";
import { Documents, Reconciliation, RunReview } from "./workflow-ui";
import { CashFlowWorkspace } from "./cash-flow";
import { PlanningWorkspace } from "./planning";
import { OrganizationWorkspace } from "./organization";
import { FixedAssets } from "./fixed-assets";
import { Inventory } from "./inventory";

const NAV = [
  { name: "Overview", icon: LayoutGrid }, { name: "Documents", icon: FileText }, { name: "Invoices", icon: Wallet }, { name: "Foreign invoices", icon: Receipt },
  { name: "Bank reconciliation", icon: GitCompareArrows }, { name: "General ledger", icon: BookOpen },
  { name: "Foreign bank", icon: GitCompareArrows },
  { name: "GST reconciliation", icon: Receipt }, { name: "Reports", icon: Activity }, { name: "Cash flow", icon: Wallet },
  { name: "Planning", icon: Activity },
  { name: "Fixed assets", icon: BookOpen },
  { name: "Inventory", icon: LayoutGrid },
  { name: "Approvals", icon: ListChecks }, { name: "Exceptions", icon: Activity },
  { name: "Evidence", icon: ShieldCheck }, { name: "Agents", icon: CircleHelp }, { name: "Workflows", icon: Workflow }, { name: "Integrations", icon: Cable },
  { name: "Organization", icon: ShieldCheck },
] as const;
type View = typeof NAV[number]["name"];
const key = (name: View) => name.toLowerCase().replaceAll(" ", "-");
const demoReader = "paper-and-ink";
const managed = "managed-session";

function requestFor(token: string, company?: string): Api {
  return async <T,>(path: string, options?: RequestInit) => {
    const headers = new Headers(options?.headers);
    if (token && token !== managed) headers.set("Authorization", `Bearer ${token}`);
    if (company) headers.set("X-FinTessera-Company", company);
    const response = await fetch(`/api/books${path}`, { ...options, headers, cache: "no-store" });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.detail ?? "The request could not be completed.");
    }
    if (response.headers.get("content-type")?.startsWith("text/csv")) return await response.text() as T;
    return await response.json() as T;
  };
}

export default function Workspace({ demo, oidcFailed }: { demo: boolean; oidcFailed: boolean }) {
  const [token, setToken] = useState(demo ? demoReader : "");
  const [identity, setIdentity] = useState<WorkspaceIdentity>();
  const [portfolio, setPortfolio] = useState<Portfolio>();
  const [switching, setSwitching] = useState(false);
  const [error, setError] = useState(oidcFailed ? "Identity provider sign-in could not be completed. Start again or contact your workspace operator." : "");
  const [identityProvider, setIdentityProvider] = useState(false);
  const [enrollment, setEnrollment] = useState<{ workspace: string; username: string }>();
  const [signing, setSigning] = useState(false);

  useEffect(() => {
    let live = true;
    if (!demo) requestFor("")<{ available: boolean }>("/auth/oidc/available")
      .then(value => { if (live) setIdentityProvider(value.available && location.protocol === "https:"); })
      .catch(() => {});
    if (!demo) requestFor(managed)<WorkspaceIdentity>("/workspace")
      .then(value => { if (live) { setIdentity(value); setToken(managed); } })
      .catch(() => {});
    return () => { live = false; };
  }, [demo]);

  useEffect(() => {
    let live = true;
    if (token) requestFor(token)<WorkspaceIdentity>("/workspace")
      .then(value => { if (live) setIdentity(value); })
      .catch(err => { if (live) { setError(err.message); setToken(""); } });
    return () => { live = false; };
  }, [token]);

  useEffect(() => {
    if (token !== managed) return;
    let live = true;
    requestFor(managed)<Portfolio>("/workspace/portfolio")
      .then(value => { if (live) setPortfolio(value); })
      .catch(err => { if (live) setError(err.message); });
    return () => { live = false; };
  }, [token]);

  async function switchCompany(id: string) {
    if (!portfolio || switching || id === identity?.id) return;
    setError("");
    setSwitching(true);
    try {
      const next = await requestFor(managed, id === portfolio.home ? undefined : id)<WorkspaceIdentity>("/workspace");
      setIdentity(next);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSwitching(false);
    }
  }

  if (token && identity) return <Books key={`${token}:${identity.id}`} token={token} identity={identity} switching={switching}
    showFirmTasks={Boolean(portfolio && portfolio.companies.length > 1 && identity.id === portfolio.home)}
    canManage={portfolio?.can_manage === true && identity.id === portfolio.home}
    companyPicker={portfolio && portfolio.companies.length > 1 && <div className="company-switch">
      <label htmlFor="active-company">Company</label>
      <select id="active-company" value={identity.id} disabled={switching}
        onChange={event => void switchCompany(event.target.value)}>
        {portfolio.companies.map(company => <option key={company.id} value={company.id}>{company.name}</option>)}
      </select>
    </div>}
    onExit={() => {
      if (token === managed) {
        void requestFor(managed)("/auth/logout", {method:"POST"})
          .then(() => { setIdentity(undefined); setPortfolio(undefined); setError(""); setToken(""); })
          .catch(err => setError(err.message));
      } else {
        setIdentity(undefined);
        setToken("");
      }
    }} authError={error} />;
  async function enterManaged(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setSigning(true);
    setError("");
    try {
      const api = requestFor(managed);
      await api("/auth/login", json(fields));
      const user = await api<WorkspaceIdentity>("/workspace");
      setIdentity(user);
      setToken(managed);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSigning(false);
    }
  }
  function enter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const field = new FormData(event.currentTarget).get("credential");
    if (typeof field === "string" && field.trim()) {
      setError("");
      setToken(field.trim());
    }
  }

  async function acceptInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    setSigning(true);
    setError("");
    try {
      const member = await requestFor(managed)<{ workspace: string; username: string }>(
        "/auth/accept-invitation", json(fields));
      form.reset();
      setEnrollment(member);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSigning(false);
    }
  }

  async function enterWithProvider() {
    setSigning(true);
    setError("");
    try {
      const signIn = await requestFor(managed)<{ authorization_url: string }>("/auth/oidc/start", { method: "POST" });
      location.assign(signIn.authorization_url);
    } catch (err) {
      setError((err as Error).message);
      setSigning(false);
    }
  }

  return <main className="login">
    <Link className="brand" href="/"><Image src="/mark.svg" width={36} height={36} alt="" /> FinTessera</Link>
    <section className="login-panel">
      <p className="eyebrow">Accounting workspace</p>
      <h1>Access your books</h1>
      {identityProvider && <button type="button" className="button" onClick={() => void enterWithProvider()}
        disabled={signing || !!token}>Sign in with identity provider</button>}
      <form onSubmit={enterManaged}>
        {enrollment && <p role="status" className="notice">Invitation accepted. Sign in to workspace {enrollment.workspace} as {enrollment.username}.</p>}
        <label htmlFor="member-workspace">Workspace ID</label>
        <input id="member-workspace" name="workspace" required maxLength={40} autoComplete="off" />
        <label htmlFor="member-username">Username</label>
        <input id="member-username" name="username" required maxLength={64} autoComplete="username" />
        <label htmlFor="member-password">Password</label>
        <input id="member-password" name="password" type="password" required maxLength={128} autoComplete="current-password" />
        <button className="button primary" disabled={signing || !!token}>{signing ? "Signing in…" : "Sign in"}</button>
      </form>
      <form onSubmit={enter}>
        <label htmlFor="credential">Workspace credential</label>
        <input id="credential" name="credential" type="password" required autoComplete="off" />
        <button className="button primary" disabled={!!token}>{token ? "Connecting…" : "Open workspace"} <ArrowRight size={16} aria-hidden /></button>
      </form>
      <details>
        <summary className="disclosure-summary">Accept a company invitation</summary>
        <form onSubmit={acceptInvitation}>
          <label htmlFor="company-invitation">Invitation code</label>
          <input id="company-invitation" name="invitation" type="password" required minLength={43} maxLength={43} autoComplete="off" />
          <label htmlFor="invitation-password">Choose a password</label>
          <input id="invitation-password" name="password" type="password" required minLength={12} maxLength={128} autoComplete="new-password" />
          <button type="submit" className="button" disabled={signing || !!token}>Accept invitation</button>
        </form>
      </details>
      {error && <p className="notice error" role="alert">{error}</p>}
      <Link href="/workspace?demo=1" onClick={() => { setError(""); setToken(demoReader); }}>Open synthetic demo</Link>
    </section>
  </main>;
}

function Books({ token, identity, companyPicker, switching, canManage, showFirmTasks, onExit, authError }: {
  token: string; identity: WorkspaceIdentity; companyPicker: ReactNode; switching: boolean; canManage: boolean; showFirmTasks: boolean;
  onExit: () => void; authError: string;
}) {
  const [view, setView] = useState<View>("Overview");
  const [navOpen, setNavOpen] = useState(false);
  const [run, setRun] = useState<Run>();
  const [version, setVersion] = useState(0);
  const company = identity.portfolio_view ? identity.id : undefined;
  const api = useMemo(() => requestFor(token, company), [token, company]);
  const sections = useMemo(() => NAV.filter(item => item.name !== "Organization" || canManage), [canManage]);
  function go(v: View) { setRun(undefined); setView(v); setNavOpen(false); }
  useEffect(() => {
    const read = () => {
      const next = sections.find(n => key(n.name) === location.hash.slice(1));
      setView(next?.name ?? "Overview");
      setRun(undefined);
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, [sections]);
  const refresh = () => setVersion(value => value + 1);
  const review = (item: Run) => setRun(item);

  return <div className="workspace">
    <a className="skip" href="#main-content" onClick={event => {
      event.preventDefault(); document.getElementById("main-content")?.focus();
    }}>Skip to content</a>
    <aside className="sidebar">
      <Link href="/" className="brand"><Image src="/mark.svg" width={32} height={32} alt="" /> FinTessera</Link>
      <div className="company"><span className="avatar" aria-hidden>{identity.name.split(" ").slice(0, 2).map(part => part[0]).join("")}</span><div><strong>{identity.name}</strong><small>{identity.synthetic ? "Synthetic workspace" : "Accounting workspace"}</small></div></div>
      {companyPicker}
      <nav aria-label="Workspace">
        <p className="eyebrow">Workspace</p>
        <button type="button" className="button nav-toggle" aria-expanded={navOpen}
          aria-controls="workspace-navigation" onClick={() => setNavOpen(value => !value)}>
          <Menu size={17} aria-hidden /> Workspace menu
        </button>
        <div id="workspace-navigation" className="nav-links" data-open={navOpen}>
          {sections.map(({ name, icon: Icon }) =>
          <a key={name} href={`#${key(name)}`} aria-current={view === name ? "page" : undefined} onClick={() => go(name)}>
            <Icon size={18} aria-hidden /><span>{name}</span></a>)}
        </div>
      </nav>
      <div className="sidebar-foot">
        <Link href="/#workflow"><CircleHelp size={17} aria-hidden /> Product guide</Link>
        <button className="text-button" onClick={onExit} disabled={switching}><LogOut size={17} aria-hidden /> Sign out</button>
      </div>
    </aside>
    <main className="workspace-main" id="main-content" tabIndex={-1}>
      <div className="topbar"><span>Workspace <ChevronRight size={14} aria-hidden /> <strong>{view}</strong></span>
        <div className="top-controls"><CommandMenu views={sections.map(item => item.name)} go={name => {
          const selected = sections.find(item => item.name === name);
          if (selected) { go(selected.name); location.hash = key(selected.name); }
        }} /><span className="pill">{identity.role}</span></div></div>
      <div className="content">
        {identity.portfolio_view && <p className="notice">You have read-only access to {identity.name}.</p>}
        {authError && <p role="alert" className="notice error">{authError}</p>}
        {run ? <RunReview key={run.id} run={run} api={api} identity={identity} close={() => { setRun(undefined); refresh(); }} refresh={refresh} /> :
          <>
            <div className="page-heading">
              <div><h1>{view}</h1><p>{descriptions[view]}</p></div>
              {view === "Overview" && !identity.portfolio_view && <a className="button primary" href="#documents" onClick={() => go("Documents")}><Upload size={17} aria-hidden /> Upload invoice</a>}
            </div>
            {view === "Overview" && <>{showFirmTasks && <FirmTasks api={api} version={version} />}<Dashboard api={api} version={version} /></>}
            {view === "Foreign invoices" && <ForeignInvoices api={api} identity={identity} review={review} />}
            {view === "Invoices" && <>{!identity.portfolio_view && <ShopifyReview api={api} />}
              <Invoices api={api} identity={identity} version={version} review={review} /></>}
            {view === "Documents" && <>{identity.role === "preparer" && !identity.portfolio_view && <DriveCollection api={api} onImport={refresh} />}
              <Documents api={api} identity={identity} version={version} refresh={refresh} review={review} /></>}
            {view === "Bank reconciliation" && <>{!identity.portfolio_view &&
              <StripePayout api={api} identity={identity} refresh={refresh} />}<Reconciliation api={api} identity={identity} version={version} refresh={refresh} /></>}
            {view === "Foreign bank" && <ForeignBank api={api} identity={identity} />}
            {view === "General ledger" && <Ledger api={api} version={version} />}
            {view === "GST reconciliation" && <GstComparison api={api} />}
            {view === "Reports" && <Reports api={api} version={version} />}
            {view === "Cash flow" && <CashFlowWorkspace api={api} identity={identity} />}
            {view === "Planning" && <PlanningWorkspace api={api} identity={identity} />}
            {view === "Fixed assets" && <FixedAssets api={api} identity={identity} />}
            {view === "Inventory" && <Inventory api={api} identity={identity} />}
            {view === "Organization" && canManage && <OrganizationWorkspace api={api} />}
            {view === "Exceptions" && <><AccountingCases api={api} identity={identity} /><ExceptionInbox api={api} /></>}
            {view === "Approvals" && <Resource<Run[]> api={api} path="/runs" version={version}>
              {items => <RunTable items={items.filter(item => item.status === "pending" || item.status === "approved")} review={review} />}</Resource>}
            {view === "Workflows" && <WorkflowBuilder api={api} identity={identity} />}
            {view === "Agents" && <Agents api={api} />}
            {view === "Integrations" && <Integrations api={api} />}
            {view === "Evidence" && <Resource<Event[]> api={api} path="/evidence" version={version}>
              {events => <Table headings={["Event", "Actor", "Reference", "Time"]} rows={events.map(event => [
                human(event.action), event.actor, <code key={event.subject}>{event.subject}</code>,
                new Date(event.occurred * 1000).toLocaleString()])} empty="No audit events have been recorded." />}</Resource>}
          </>}
      </div>
    </main>
  </div>;
}

const descriptions: Record<View, string> = {
  Overview: "Balances, exceptions, and recent accounting activity.",
  "Foreign invoices": "Quote an invoice using an exact dated rate, then prepare the INR journal.",
  Invoices: "Review posted payables, receivables, and payment allocations.",
  Documents: "Upload an invoice and prepare a balanced journal for review.",
  "Bank reconciliation": "Compare bank statement movements with posted cash entries.",
  "Foreign bank": "Reconcile original-currency statement amounts and converted INR journals.",
  "General ledger": "Read posted journals and download independent verification.",
  "GST reconciliation": "Compare normalized extracts and inspect mismatches.",
  Reports: "Review the trial balance, balance sheet, and profit and loss totals.",
  "Cash flow": "Review operating, investing and financing cash movements with journal evidence.",
  Planning: "Compare budgets with posted balances and model upcoming invoice cash movements.",
  "Fixed assets": "Track capitalization, depreciation, and carrying values against the ledger.",
  Inventory: "Review warehouse quantities, moving-average valuation and cost of goods sold.",
  Organization: "Manage client read access and review organization changes.",
  Exceptions: "See open bank, document, and approval items in one queue.",
  Approvals: "Review proposed entries before posting to the ledger.",
  Evidence: "Follow the audit history from preparation through verification.",
  Workflows: "Build versioned sequences and review durable execution checkpoints.",
  Agents: "Plan and run accounting checks on this workspace.",
  Integrations: "Inspect supported connector operations and their verification status.",
};

export function useResource<T>(api: Api, path: string, version: number) {
  const [state, setState] = useState<{ value?: T; error?: string }>({});
  useEffect(() => {
    let live = true;
    api<T>(path).then(value => { if (live) setState({ value }); })
      .catch(error => { if (live) setState({ error: error.message }); });
    return () => { live = false; };
  }, [api, path, version]);
  return state;
}

export function Resource<T>({api, path, version, children}: {api: Api; path: string; version: number; children: (value: T) => ReactNode}) {
  const state = useResource<T>(api, path, version);
  if (state.error) return <p className="notice error" role="alert">{state.error}</p>;
  if (state.value === undefined) return <p role="status" className="muted">Loading accounting records…</p>;
  return children(state.value);
}

export function Table({ headings, rows, empty, label }: { headings: string[]; rows: ReactNode[][]; empty: string; label?: string }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return <div className="table-scroll" tabIndex={0} role="region" aria-label={label ?? `${headings[0]} table`}>
    <table><thead><tr>{headings.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((row, i) => <tr key={i}>{row.map((col, j) => <td key={j}>{col}</td>)}</tr>)}</tbody></table>
  </div>;
}

export function human(status: string) { return status.replaceAll("_", " ").replace(/^./, c => c.toUpperCase()); }

export function RunTable({items, review}: {items: Run[]; review: (run: Run) => void}) {
  return <Table headings={["Proposed entry", "Posting date", "State", "Action"]}
    rows={items.map(run => [run.proposal.memo, run.proposal.booked, <span className="pill" key="state">{human(run.status)}</span>,
      <button className="text-button" key="review" onClick={() => review(run)}>Review <ArrowRight size={15} aria-hidden /></button>])}
    empty="No entries in this queue." />;
}

function Dashboard({ api, version }: { api: Api; version: number }) {
  return <>
    <Resource<Overview> api={api} path="/overview" version={version}>{data => <>
      <section className="metrics" aria-label="Key balances">
        <div className="metric featured"><span><Wallet size={17} aria-hidden /> Cash position</span><strong>{money(data.cash)}</strong><small>Operating bank</small></div>
        <div className="metric"><span>Trade receivables</span><strong>{money(data.receivables)}</strong><small>General ledger balance</small></div>
        <div className="metric"><span>Trade payables</span><strong>{money(data.payables)}</strong><small>General ledger balance</small></div>
      </section>
      <div className="overview-grid">
        <section className="panel performance"><div className="panel-heading"><h2>Profit and loss</h2><span className="pill">All posted dates</span></div>
          <div className="bars">
            {([["Revenue", data.revenue], ["Expenses", data.expenses]] as const).map(([label, amount]) =>
              <div className="bar-row" key={label}><div><span>{label}</span><strong>{money(amount)}</strong></div>
                <div className="bar-track" aria-hidden><div className={label === "Expenses" ? "expense-bar" : ""} style={{
                  width: `${100 * Math.abs(amount) / Math.max(1, Math.abs(data.revenue), Math.abs(data.expenses))}%`
                }} /></div></div>)}
          </div><p className="net">Net result <strong>{money(data.revenue - data.expenses)}</strong></p>
        </section>
        <section className="panel inbox"><div className="panel-heading"><h2>Needs review</h2></div>
          <a href="#approvals"><ListChecks size={19} aria-hidden /><span>Pending approvals</span><strong>{data.pending}</strong><ChevronRight size={15} aria-hidden /></a>
          <a href="#bank-reconciliation"><GitCompareArrows size={19} aria-hidden /><span>Unreconciled bank rows</span><strong>{data.unmatched}</strong><ChevronRight size={15} aria-hidden /></a>
        </section>
      </div>
    </>}</Resource>
    <section className="panel recent"><div className="panel-heading"><h2>Recent journals</h2><a href="#general-ledger">Open ledger <ArrowRight size={15} aria-hidden /></a></div>
      <Resource<Journal[]> api={api} path="/journals" version={version}>{items =>
        <Table headings={["Journal", "Posting date", "Debits"]} rows={items.slice(0, 5).map(item =>
          [item.memo, item.booked, money(item.lines.reduce((sum, line) => sum + line.debit, 0))])} empty="No posted journals." />}
      </Resource></section>
  </>;
}

type Graph = {
  nodes: {id: string; label: string; kind: string}[];
  edges: {from: string; to: string; relation: string}[];
};

function EvidenceTrace({ api, path, version }: {api: Api; path: string; version: number}) {
  return <Resource<Graph> api={api} path={path} version={version}>
    {graph => <ol className="evidence-list">{graph.nodes.map(node =>
      <li key={node.id}><strong>{node.label}</strong> · {human(node.kind)}
        <ul>{graph.edges.filter(edge => edge.from === node.id).map(edge =>
          <li key={edge.to + edge.relation}>{human(edge.relation)} {graph.nodes.find(candidate => candidate.id === edge.to)?.label}</li>
        )}</ul>
      </li>
    )}</ol>}
  </Resource>;
}

function downloadJson(name: string, value: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Ledger({ api, version }: {api: Api; version: number}) {
  const [error, setError] = useState("");
  const [trace, setTrace] = useState<string>();
  async function download(id: string) {
    setError("");
    try {
      const evidence = await api<unknown>(`/journals/${id}/verification`);
      downloadJson(`verification-${id}.json`, evidence);
    } catch (err) { setError((err as Error).message); }
  }
  return <>
    {error && <p role="alert" className="notice error">{error}</p>}
    <Resource<Journal[]> api={api} path="/journals" version={version}>{items => <div className="journal-list">{items.map(item =>
      <details className="panel" key={item.id}><summary><span><strong>{item.memo}</strong><small>{item.booked}</small></span>
        <strong>{money(item.lines.reduce((sum, line) => sum + line.debit, 0))}</strong></summary>
        <div className="detail-body"><JournalLines lines={item.lines} />
          <details onToggle={event => { if (event.currentTarget.open) setTrace(item.id); }}><summary>Trace evidence</summary>
            {trace === item.id && <EvidenceTrace api={api} path={"/journals/" + item.id + "/evidence-graph"} version={version} />}
          </details>
          <button className="button" onClick={() => download(item.id)}><ArrowDownToLine size={16} aria-hidden /> Download verification</button></div>
      </details>)}{items.length === 0 && <p className="empty">No posted journals.</p>}</div>}</Resource>
  </>;
}

export function JournalLines({ lines }: { lines: Journal["lines"] }) {
  return <Table headings={["Account code", "Debit", "Credit"]} rows={lines.map(line =>
    [line.account, money(line.debit), money(line.credit)])} empty="No journal lines." />;
}

function Reports({ api, version }: { api: Api; version: number }) {
  const [through, setThrough] = useState("");
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [selected, setSelected] = useState<{ journalId: string; trigger: HTMLButtonElement }>();
  const evidencePanel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (selected) evidencePanel.current?.focus();
  }, [selected]);

  const query = through ? "?through=" + encodeURIComponent(through) : "";
  return <>
    <label className="report-date">Through posting date <input type="date" value={through} onChange={event => {
      setThrough(event.target.value); setSelected(undefined);
    }} /></label>
    <Resource<Totals> api={api} path={"/reports" + query} version={version}>{data => <>
      <div className="metrics">
        <div className="metric"><span>Assets</span><strong>{money(data.asset)}</strong></div>
        <div className="metric"><span>Liabilities</span><strong>{money(data.liability)}</strong></div>
        <div className="metric"><span>Equity including earnings</span><strong>{money(data.equity + data.profit)}</strong></div>
      </div>
      <section className="panel"><div className="panel-heading"><h2>Trial balance</h2>
        <span className="pill">{data.debits === data.credits ? <><Check size={15} aria-hidden /> Balanced</> : "Imbalanced"}</span></div>
        <Table headings={["Account", "Type", "Debit", "Credit", "Balance"]} rows={[
          ...data.accounts.map(row => [`${row.code} · ${row.account}`, human(row.type), money(row.debit), money(row.credit), money(row.balance)]),
          ["Total", "", money(data.debits), money(data.credits), ""],
        ]} empty="No account balances available." /></section>
    </>}</Resource>
    <details className="panel" open={evidenceOpen}>
      <summary className="panel-heading" onClick={event => {
        event.preventDefault();
        if (evidenceOpen) setSelected(undefined);
        setEvidenceOpen(!evidenceOpen);
      }}>Report evidence</summary>
      {evidenceOpen && <Resource<{totals: Totals; truncated: boolean; contribution_limit: number;
        contributions: {account: string; journal: string; booked: string; debit_minor: number; credit_minor: number}[]}>
        api={api} path={"/reports/evidence" + query} version={version}>{data => <>
          <div className="panel-heading">
            {data.truncated && <p>Showing the latest {data.contribution_limit} account and journal contributions.</p>}
            <button type="button" className="button" onClick={() => downloadJson("report-evidence.json", data)}>Download report evidence</button>
          </div>
          <Table headings={["Account", "Posting date", "Debit", "Credit", "Evidence"]} label="Report evidence contributions"
            rows={data.contributions.map(item => [item.account, item.booked, money(item.debit_minor), money(item.credit_minor),
              <button type="button" key={item.journal + item.account} className="button"
                onClick={event => setSelected({ journalId: item.journal, trigger: event.currentTarget })}>Trace journal</button>,
            ])} empty="No posted journals contribute to this report." />
          {selected && <section ref={evidencePanel} tabIndex={-1} className="detail-body" aria-label="Selected journal evidence">
            <EvidenceTrace key={selected.journalId} api={api}
              path={"/journals/" + selected.journalId + "/evidence-graph"} version={version} />
            <button type="button" className="button" onClick={() => selected.trigger.focus()}>Back to report evidence</button>
          </section>}
        </>}</Resource>}
    </details>
  </>;
}
