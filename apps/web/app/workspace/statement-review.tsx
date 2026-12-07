"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api } from "./types";
import { json, money } from "./types";
import { Table } from "./workspace";

const labels = {
  matched: "Matched", amount_difference: "Amount differs",
  statement_only: "Statement only", books_only: "Books only",
};

type Comparison = {
  party: string; as_of: string; direction: "purchase" | "sale"; needs_review: boolean;
  statement_minor: number; books_minor: number; difference_minor: number;
  statement_sha256: string;
  lines: { invoice: string; status: keyof typeof labels; statement_minor: number; books_minor: number;
    difference_minor: number; journal_id: string | null }[];
};

export function StatementReview({ api }: { api: Api }) {
  const [report, setReport] = useState<Comparison>();
  const [workbook, setWorkbook] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const file = fields.get("statement");
    if (!(file instanceof File) || !file.size) return;
    setReport(undefined);
    setError("");
    if (file.size > (workbook ? 2 * 1024 : 128) * 1024) {
      setError(workbook ? "The statement workbook must be 2 MiB or smaller." : "The statement must be 128 KiB or smaller.");
      return;
    }
    setBusy(true);
    try {
      if (workbook) {
        const query = new URLSearchParams({party: String(fields.get("party")), direction: String(fields.get("direction")),
          as_of: String(fields.get("as_of"))});
        setReport(await api<Comparison>(`/invoices/reconcile-statement-workbook?${query}`, {
          method: "POST", body: file, headers: {"Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
        }));
        return;
      }
      let statement: unknown;
      try { statement = JSON.parse(await file.text()); }
      catch { throw new Error("Choose a valid JSON statement."); }
      setReport(await api<Comparison>("/invoices/reconcile-statement", json(statement)));
    } catch (issue) {
      setError((issue as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel" aria-labelledby="statement-review-title">
    <form className="upload-panel statement-upload" onSubmit={compare}>
      <h2 id="statement-review-title">Reconcile a statement</h2>
      <p>Upload a supplier or customer open-item statement in INR.</p>
      <label>Statement file<input name="statement" type="file" accept=".json,.xlsx,application/json" required
        disabled={busy} onChange={event => {
          setWorkbook(event.target.files?.[0]?.name.toLowerCase().endsWith(".xlsx") ?? false);
          setReport(undefined);
          setError("");
        }} /></label>
      {workbook && <>
        <label>Counterparty<input name="party" required maxLength={80} /></label>
        <label>Statement date<input type="date" name="as_of" required /></label>
        <label>Statement type<select name="direction">
          <option value="purchase">Supplier</option><option value="sale">Customer</option>
        </select></label>
      </>}
      <div><button disabled={busy} className="button primary">{busy ? "Comparing…" : "Compare statement"}</button></div>
    </form>
    {error && <p role="alert" className="notice error">{error}</p>}
    {report && <>
      <p className="net" role="status"><span>{report.party} · {report.as_of} · {report.needs_review ? "Review required" : "Matched"}</span>
        <strong>{money(report.difference_minor)} difference</strong></p>
      <Table headings={["Statement balance", "Book balance", "Difference"]}
        rows={[[money(report.statement_minor), money(report.books_minor), money(report.difference_minor)]]} empty="" />
      <Table headings={["Invoice reference", "Result", "Statement", "Books", "Difference", "Posted journal"]}
        rows={report.lines.map(row => [row.invoice, labels[row.status], money(row.statement_minor),
          money(row.books_minor), money(row.difference_minor), row.journal_id ?? "—"])}
        empty="No open invoice items in the statement or books." />
    </>}
  </section>;
}
