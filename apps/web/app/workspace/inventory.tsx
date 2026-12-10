"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, WorkspaceIdentity } from "./types";
import { json, money } from "./types";
import { Resource, human } from "./workspace";

type Catalog = {products: {sku: string; name: string}[]; warehouses: {code: string; name: string}[]};
type Valuation = {status: string; products: {
  sku: string; name: string; unit: string; quantity_units: number; quantity_digits: number; stock_value_minor: number;
  ledger_value_minor: number; difference_minor: number; warehouses: Record<string, number>;
  movements: {reference: string; action: string; booked: string; quantity_delta: number; value_delta: number; verification_path: string | null}[];
}[]};
const actions = ["opening", "purchase", "issue", "purchase_return", "sales_return", "adjust_in", "adjust_out", "transfer"] as const;

function quantity(units: number, digits: number) {
  return (units / 10 ** digits).toLocaleString("en-IN", { maximumFractionDigits: digits });
}

export function Inventory({api, identity}: {api: Api; identity: WorkspaceIdentity}) {
  const [through, setThrough] = useState(new Date().toISOString().slice(0, 10));
  const [revision, setRevision] = useState(0);
  const [action, setAction] = useState<typeof actions[number]>("opening");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [selected, setSelected] = useState("");
  const [verification, setVerification] = useState("");
  const preparer = identity.role === "preparer";
  async function save(event: FormEvent<HTMLFormElement>, path: string, notice: string) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    const body: Record<string, string | number> = {};
    for (const [key, value] of Object.entries(fields)) body[key] =
      ["quantity_digits", "quantity_units", "amount_minor"].includes(key) ? Number(value) : String(value);
    if (path === "movement") {
      path = "/inventory/products/" + encodeURIComponent(String(body.sku)) + (action === "transfer" ? "/transfers" : "/drafts");
      delete body.sku;
      if (action !== "transfer") body.action = action;
    }
    setBusy(true);
    setError("");
    setFeedback("");
    try {
      await api(path, json(body));
      setRevision(value => value + 1);
      setFeedback(notice);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const receipt = action === "opening" || action === "purchase" || action === "adjust_in";
  const offset = action === "opening" || action === "purchase" || action === "purchase_return";
  return <>
    {error && <p role="alert" className="notice error">{error}</p>}
    {feedback && <p role="status" className="notice">{feedback}</p>}
    {preparer && <section className="panel" aria-label="Inventory operations">
      <div className="panel-heading"><h2>Inventory operations</h2></div>
      <details className="candidate"><summary className="disclosure-summary">Add a product</summary>
        <form className="actions" onSubmit={event => void save(event, "/inventory/products", "SKU saved.")}>
          <label>SKU<input name="sku" required maxLength={40} /></label>
          <label>Product name<input name="name" required maxLength={120} /></label>
          <label>Unit of measure<input name="unit" required maxLength={20} /></label>
          <label>Quantity decimal places<input type="number" name="quantity_digits" min={0} max={6} defaultValue={0} required /></label>
          <label>Stock control code<input name="control" pattern="[0-9]{4}" required /></label>
          <label>Cost of goods sold code<input name="cogs" pattern="[0-9]{4}" required /></label>
          <label>Inventory variance code<input name="variance" pattern="[0-9]{4}" required /></label>
          <button className="button" disabled={busy}>Save product</button>
        </form>
        <p>Use an unused stock control account code from 1300 to 1499.</p>
      </details>
      <details className="candidate"><summary className="disclosure-summary">Add a warehouse</summary>
        <form className="actions" onSubmit={event => void save(event, "/inventory/warehouses", "Warehouse saved.")}>
          <label>Warehouse code<input name="code" required maxLength={40} /></label>
          <label>Warehouse name<input name="name" required maxLength={120} /></label>
          <button className="button" disabled={busy}>Save warehouse</button>
        </form>
      </details>
      <details className="candidate"><summary className="disclosure-summary">Record a stock movement</summary>
        <Resource<Catalog> api={api} path="/inventory/catalog" version={revision}>{catalog => catalog.products.length && catalog.warehouses.length ?
          <form className="actions" onSubmit={event => void save(event, "movement", action === "transfer" ?
            "Warehouse transfer recorded." : "Stock movement draft saved for independent approval.")}>
            <label>Product<select name="sku">{catalog.products.map(row => <option key={row.sku} value={row.sku}>{row.name}</option>)}</select></label>
            <label>Warehouse<select name="warehouse">{catalog.warehouses.map(row => <option key={row.code} value={row.code}>{row.name}</option>)}</select></label>
            <label>Movement<select value={action} onChange={event => setAction(event.target.value as typeof action)}>
              {actions.map(kind => <option key={kind} value={kind}>{human(kind)}</option>)}
            </select></label>
            <label>Booked date<input type="date" name="booked" required /></label>
            <label>Source reference<input name="reference" required maxLength={80} /></label>
            <label>Quantity in smallest stock units<input type="number" name="quantity_units" min={1} max={1e9} required /></label>
            {receipt && <label>Receipt total in paise<input type="number" name="amount_minor" min={1} max={1e12} required /></label>}
            {offset && <label>Offset account<input name="offset_account" pattern="[0-9]{4}" required /></label>}
            {action.endsWith("_return") && <label>Original journal ID<input name="source_journal" required maxLength={36} /></label>}
            {action === "transfer" && <label>Destination<select name="destination">
              {catalog.warehouses.map(row => <option key={row.code} value={row.code}>{row.name}</option>)}</select></label>}
            <button className="button primary" disabled={busy}>{action === "transfer" ? "Record transfer" : "Prepare movement draft"}</button>
          </form> : <p>Add stock products and warehouses first.</p>}</Resource>
      </details>
    </section>}
    <section className="panel" aria-label="Inventory valuation">
      <div className="panel-heading"><h2>Inventory valuation</h2><label>Through date<input type="date" value={through}
        onChange={event => { if (event.target.value) setThrough(event.target.value); }} /></label></div>
      <Resource<Valuation> api={api} path={"/inventory?through=" + through} version={revision}>{report => <>
        {report.products.length ? <div className="table-scroll" role="region" aria-label="Stock and ledger valuation" tabIndex={0}><table>
          <thead><tr><th scope="col">Product</th><th scope="col">Quantity</th><th scope="col">Stock value</th><th scope="col">Ledger</th><th scope="col">Difference</th><th scope="col">Evidence</th></tr></thead>
          <tbody>{report.products.map(row => <tr key={row.sku}><th scope="row">{row.sku} · {row.name}</th>
            <td>{quantity(row.quantity_units, row.quantity_digits)} {row.unit}</td><td>{money(row.stock_value_minor)}</td>
            <td>{money(row.ledger_value_minor)}</td><td>{money(row.difference_minor)}</td>
            <td><button type="button" className="button" onClick={() => { setSelected(row.sku); setVerification(""); }}
              aria-label={"Inspect " + row.sku}>Inspect</button></td></tr>)}</tbody>
        </table></div> : <p className="empty">No stock products have been configured.</p>}
        {report.products.filter(row => row.sku === selected).map(row => <div className="candidate" key={row.sku}>
          <h3>{row.name} movement history</h3>
          <p>{Object.entries(row.warehouses).map(([name, units]) => name + " · " + quantity(units, row.quantity_digits)).join(", ")}</p>
          <ul className="journal-list">{row.movements.map(movement => <li key={movement.reference}>
            <span>{movement.booked} · {human(movement.action)} · {quantity(movement.quantity_delta, row.quantity_digits)} {row.unit} · {money(movement.value_delta)}</span>
            {movement.verification_path && <button type="button" className="button"
              onClick={() => setVerification(movement.verification_path!)}>Verify journal</button>}
          </li>)}</ul>
          {verification && <Resource<{status: string; journal: {lines: {account: string; debit: number; credit: number}[]}}>
            api={api} path={verification} version={revision}>{result => <div className="notice">
            <strong>Journal {result.status}</strong><ul>{result.journal.lines.map((line, index) =>
              <li key={index}>{line.account} · Debit {money(line.debit)} · Credit {money(line.credit)}</li>)}</ul>
          </div>}</Resource>}
        </div>)}
      </>}</Resource>
    </section>
  </>;
}
