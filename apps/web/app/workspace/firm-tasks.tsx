"use client";

import { useState } from "react";
import type { Api } from "./types";
import { Resource } from "./workspace";

type CompanyTasks = { id: string; name: string; open_cases: number; priority_cases: number;
  case_reviews: number; overdue_cases: number; missing_documents: number; close_reviews: number; schedule_exceptions: number };
type Summary = { companies: CompanyTasks[]; truncated: boolean };

export function FirmTasks({ api, version }: { api: Api; version: number }) {
  const [cutoff, setCutoff] = useState(new Date().toISOString().slice(0, 10));
  return <section className="panel" aria-labelledby="firm-tasks-heading">
    <div className="panel-heading">
      <h2 id="firm-tasks-heading">Portfolio tasks</h2>
      <label>Review through<input type="date" value={cutoff} onChange={event => setCutoff(event.target.value)} /></label>
    </div>
    {cutoff && <Resource<Summary> api={api} path={"/workspace/portfolio/tasks?as_of=" + cutoff} version={version}>{summary => <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Authorized company tasks">
        <table>
          <thead><tr>{["Company", "Open cases", "High priority", "Overdue cases", "Missing documents",
            "Cases to review", "Closes to review", "Schedule errors"].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{summary.companies.map(company => <tr key={company.id}>
            <th scope="row">{company.name}</th>
            <td>{company.open_cases}</td><td>{company.priority_cases}</td><td>{company.overdue_cases}</td>
            <td>{company.missing_documents}</td><td>{company.case_reviews}</td><td>{company.close_reviews}</td>
            <td>{company.schedule_exceptions}</td>
          </tr>)}</tbody>
        </table>
      </div>
      {summary.truncated && <p className="notice">Showing the first 50 companies. Select a company to see its own tasks.</p>}
    </>}</Resource>}
  </section>;
}

