"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { json, money } from "./types";
import type { Api } from "./types";

type Invoice = { id: string; number: string; total: number; direction: string; fx?: unknown };
type Order = { order_number: string; financial_status: string; total_minor: number; shipping_minor: number;
  tax_minor: number; discount_minor: number; invoice_status: string; invoice_difference_minor?: number;
  invoice?: Invoice; missing_sku_lines: number; lines: { sku: string | null; quantity_units: number }[];
  inventory: { status: string; cogs_minor: number; issues: {journal_id: string}[] } };
type Report = { orders: Order[]; order_total_minor: number };

export function ShopifyReview({ api }: { api: Api }) {
  const [report, setReport] = useState<Report>();
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [through, setThrough] = useState(new Date().toISOString().slice(0, 10));

  async function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const links = Object.fromEntries((report?.orders || []).map(order => [
      order.order_number, data.get("invoice-" + order.order_number),
    ]).filter(([, value]) => Boolean(value)));
    const stockIssues = Object.fromEntries((report?.orders || []).map(order => [
      order.order_number, String(data.get("stock-" + order.order_number) || "").split(/[\s,]+/).filter(Boolean),
    ]).filter(([, value]) => (value as string[]).length));
    const skuMapping = Object.fromEntries((report?.orders || []).flatMap(order => order.lines)
      .filter(line => line.sku && data.get("sku-" + line.sku))
      .map(line => [line.sku, data.get("sku-" + line.sku)]));
    setBusy(true);
    setError("");
    try {
      const [next, choices] = await Promise.all([
        api<Report>("/commerce/shopify/review", json({ csv_text: data.get("csv"), through, invoices: links,
          stock_issues: stockIssues, sku_mapping: skuMapping })),
        api<Invoice[]>("/invoices?through=" + through),
      ]);
      setReport(next);
      setInvoices(choices.filter(invoice => invoice.direction === "sale" && !invoice.fx));
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <details className="panel candidate commerce-review">
    <summary className="disclosure-summary">Shopify order review</summary>
    <form className="assistant-form" onSubmit={event => void review(event)}>
      <div className="actions">
        <label className="csv-field">Shopify orders CSV<textarea name="csv" rows={4} required maxLength={100000} disabled={busy}
          onChange={() => { setReport(undefined); setError(""); }} /></label>
        <label>Invoice cutoff<input type="date" required value={through} disabled={busy} onChange={event => {
          setThrough(event.target.value); setReport(undefined); setError("");
        }} /></label>
        <button className="button" disabled={busy}>{busy ? "Reviewing…" : report ? "Compare invoices" : "Review orders"}</button>
      </div>
      {error && <p role="alert" className="notice error">{error}</p>}
      {report && <>
        <p role="status" className="notice">{report.orders.length} {report.orders.length === 1 ? "order" : "orders"} · {money(report.order_total_minor)}</p>
        {report.orders.map(order => <details key={order.order_number} className="candidate">
          <summary className="disclosure-summary">{order.order_number} · {money(order.total_minor)} · {order.invoice_status.replaceAll("_", " ")}</summary>
          <p>Shopify payment status {order.financial_status.replaceAll("_", " ")}. Shipping {money(order.shipping_minor)}. Tax {money(order.tax_minor)}.
            Discount {money(order.discount_minor)}. {order.missing_sku_lines > 0 && `${order.missing_sku_lines} line items have no SKU.`}</p>
          <ul>{order.lines.map((line, index) => <li key={index}>{line.quantity_units} × {line.sku || "Unspecified SKU"}</li>)}</ul>
          {Array.from(new Set(order.lines.map(line => line.sku).filter((sku): sku is string => !!sku)))
            .map(sku => <label key={sku}>Inventory SKU for {sku}<input name={"sku-" + sku} defaultValue={sku} maxLength={40} /></label>)}
          <label>Posted stock issue journal IDs for {order.order_number}
            <input name={"stock-" + order.order_number} defaultValue={order.inventory.issues.map(issue => issue.journal_id).join(", ")}
              placeholder="UUIDs separated by commas" />
          </label>
          <p>Inventory {order.inventory.status.replaceAll("_", " ")} · Posted issue cost {money(order.inventory.cogs_minor)}</p>
          <label>Sales invoice for {order.order_number}<select name={"invoice-" + order.order_number} defaultValue={order.invoice?.id || ""}>
            <option value="">Choose a sales invoice</option>
            {invoices.map(invoice => <option key={invoice.id} value={invoice.id}>{invoice.number} · {money(invoice.total)}</option>)}
          </select></label>
          {order.invoice_difference_minor !== undefined && <p>Invoice difference {money(order.invoice_difference_minor)}</p>}
        </details>)}
      </>}
    </form>
  </details>;
}
