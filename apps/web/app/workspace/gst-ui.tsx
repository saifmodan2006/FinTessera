"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { Table, human } from "./workspace";
import type { Api } from "./types";

type Result = { summary: Record<string, number>; entries: {
  supplier_gstin: string; invoice_number: string; status: string; differences: string[];
}[] };

export function GstComparison({ api }: { api: Api }) {
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  async function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = new FormData(event.currentTarget).get("comparison");
    if (!(input instanceof File) || !input.size) return;
    setWorking(true);
    setError("");
    setResult(undefined);
    try {
      setResult(await api<Result>("/gst/compare", {method: "POST", body: input,
        headers: {"Content-Type": "application/json"}}));
    } catch (err) { setError((err as Error).message); }
    finally { setWorking(false); }
  }

  return <>
    <section className="panel upload-panel"><div><h2>Compare purchase records with GSTR-2B</h2>
      <p>Upload a normalized JSON extract with purchase and GSTR-2B rows. The comparison flags differences for an accountant to review.</p>
      <p><a href="/gstr2b-comparison.json" download>Download the synthetic example</a></p>
      <form onSubmit={compare}>
        <label htmlFor="comparison">Normalized JSON extract</label>
        <input id="comparison" name="comparison" type="file" accept=".json,application/json" required />
        <div className="actions"><button className="button primary" disabled={working}>Compare records</button></div>
      </form>
    </div></section>
    {error && <p className="notice error" role="alert">{error}</p>}
    {result && <section className="panel"><div className="panel-heading"><h2>Comparison results</h2>
      <span className="pill" role="status">{result.summary.matched} matched · {result.entries.length - result.summary.matched} for review</span></div>
      <Table headings={["Invoice", "Supplier GSTIN", "State", "Different fields"]}
        rows={result.entries.map(item => [item.invoice_number, item.supplier_gstin, human(item.status),
          item.differences.map(human).join(", ") || "—"])} empty="The extract contained no invoices." />
    </section>}
  </>;
}
