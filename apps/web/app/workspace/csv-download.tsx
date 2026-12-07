"use client";

import { useState } from "react";
import type { Api } from "./types";

export function CsvDownload({ api, path, filename, label }: { api: Api; path: string; filename: string; label: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setBusy(true);
    setError("");
    try {
      const data = await api<string>(path);
      const url = URL.createObjectURL(new Blob([data], {type: "text/csv;charset=utf-8"}));
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (issue) { setError((issue as Error).message); }
    finally { setBusy(false); }
  }

  return <>
    <button className="button" type="button" disabled={busy} onClick={download}>{busy ? "Preparing CSV…" : label}</button>
    {error && <p role="alert" className="notice error">{error}</p>}
  </>;
}
