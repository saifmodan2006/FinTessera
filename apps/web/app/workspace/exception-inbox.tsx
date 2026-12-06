"use client";

import { useState } from "react";
import { Resource, Table, human } from "./workspace";
import type { Api } from "./types";

type Item = { kind: "bank" | "document" | "approval"; reference: string; title: string; state: string; action: string };
const links = {bank: "#bank-reconciliation", document: "#documents", approval: "#approvals"};

export function ExceptionInbox({ api }: { api: Api }) {
  const [filter, setFilter] = useState("all");
  return <>
    <label className="report-date">Queue<select value={filter} onChange={e => setFilter(e.target.value)}>
      <option value="all">All items</option><option value="bank">Bank</option>
      <option value="document">Documents</option><option value="approval">Approvals</option>
    </select></label>
    <section className="panel"><div className="panel-heading"><h2>Items requiring review</h2></div>
      <Resource<Item[]> api={api} path="/exceptions" version={0}>{items => <Table
        headings={["Item", "Queue", "State", "Action"]}
        rows={items.filter(item => filter === "all" || item.kind === filter).map(item => [
          item.title, human(item.kind), human(item.state),
          <a href={links[item.kind]} key={item.reference}>{item.action}</a>
        ])} empty="No items in this queue." />}</Resource>
    </section>
  </>;
}
