"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { Api, Bank } from "./types";
import { json, money } from "./types";
import { Resource } from "./workspace";

type Match = {
  bank_rows: { reference: string; booked: string; amount_minor: number }[];
  cash_journals: { journal_id: string; booked: string; amount_minor: number }[];
  date_span_days: number; residual_minor: number; confirmable: boolean; ambiguous?: boolean; reason: string;
};

function MatchEvidence({ match }: { match: Match }) {
  return <>
    <p>{match.reason} · {match.date_span_days} days · {money(match.residual_minor)} difference</p>
    {match.ambiguous && <p>Other proposals have the same ranking. Check the source records before confirming.</p>}
    <ul>{match.bank_rows.map(bank => <li key={bank.reference}>
      Bank {bank.reference} · {bank.booked} · {money(bank.amount_minor)}
    </li>)}
      {match.cash_journals.map(journal => <li key={journal.journal_id}>
        Journal <code>{journal.journal_id}</code> · {journal.booked} · {money(journal.amount_minor)}
      </li>)}</ul>
  </>;
}

export function BankBatchReview({ row, api, approver, version, refresh }: {
  row: Bank; api: Api; approver: boolean; version: number; refresh: () => void;
}) {
  const [tolerance, setTolerance] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [releaseReason, setReleaseReason] = useState("");

  async function update(path: string, payload: object, message: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(path, json(payload));
      setNotice(message);
      setTolerance(undefined);
      setReleaseReason("");
      refresh();
    } catch (issue) { setError((issue as Error).message); }
    finally { setBusy(false); }
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTolerance(Number(new FormData(event.currentTarget).get("tolerance")));
  }

  function releaseForm(path: string) {
    return <form className="upload-panel" onSubmit={event => {
      event.preventDefault();
      void update(path, { reason: releaseReason }, "Reconciliation released.");
    }}>
      <label>Release reason<input required maxLength={80} value={releaseReason}
        onChange={event => setReleaseReason(event.target.value)} /></label>
      <button className="button" disabled={busy}>Release match</button>
    </form>;
  }

  return <>
    {error && <p className="notice error" role="alert">{error}</p>}
    {notice && <p className="notice" role="status">{notice}</p>}
    {row.batch_id && <Resource<{ evidence: Match }> api={api} version={version} path={`/bank/match-batches/${row.batch_id}`}>
      {batch => <details><summary>View confirmed reconciliation</summary>
        <MatchEvidence match={batch.evidence} />
        {approver && releaseForm(`/bank/match-batches/${row.batch_id}/release`)}
      </details>}
    </Resource>}
    {approver && row.status === "Matched" && !row.batch_id &&
      releaseForm(`/bank/release-match?${new URLSearchParams({ reference: row.reference })}`)}
    {row.status !== "Matched" && <>
      <form className="toolstrip" onSubmit={search}>
        <label>Amount tolerance in paise<input name="tolerance" type="number" min={0} max={100} defaultValue={0} required /></label>
        <button className="button" disabled={busy}>Find grouped matches</button>
      </form>
      {tolerance !== undefined && <Resource<{ proposals: Match[]; truncated: boolean }> api={api} version={version}
        path={`/bank/reconciliation-proposals?${new URLSearchParams({ reference: row.reference, tolerance_minor: String(tolerance) })}`}>
        {result => <>
          {result.truncated && <p>Showing ranked results from a limited search.</p>}
          {!result.proposals.length && <p>No matches found within the amount and date limits.</p>}
          {result.proposals.map(match => {
            const banks = match.bank_rows.map(bank => bank.reference);
            const journals = match.cash_journals.map(journal => journal.journal_id);
            return <div className="candidate" key={[...banks, ...journals].join(",")}>
              <MatchEvidence match={match} />
              {approver && match.confirmable && <button className="button primary" type="button" disabled={busy} onClick={() =>
                update("/bank/match-batches", { bank_references: banks, journal_ids: journals }, "Reconciliation confirmed.")
              }>Confirm reconciliation</button>}
            </div>;
          })}
        </>}
      </Resource>}
    </>}
  </>;
}
