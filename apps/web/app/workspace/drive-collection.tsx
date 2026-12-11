"use client";

import { useState } from "react";
import { json } from "./types";
import type { Api } from "./types";
import { Resource } from "./workspace";

type Settings = { client_id: string; api_key: string; project_number: string };
type Import = { file_id: string; version: string; review_id: string; sha256: string; modified: string };
type PickerEvent = { action: string; docs?: { id: string }[] };
type PickerBuilder = {
  setOAuthToken(token: string): PickerBuilder;
  setDeveloperKey(key: string): PickerBuilder;
  setAppId(project: string): PickerBuilder;
  setOrigin(origin: string): PickerBuilder;
  addView(view: unknown): PickerBuilder;
  setCallback(callback: (data: PickerEvent) => void): PickerBuilder;
  build(): { setVisible(visible: boolean): void };
};
type Google = {
  accounts: { oauth2: { initTokenClient(options: { client_id: string; scope: string; include_granted_scopes: boolean;
    callback: (response: { access_token?: string }) => void; error_callback: () => void;
  }): { requestAccessToken(): void } } };
  picker: { PickerBuilder: new () => PickerBuilder; ViewId: { DOCS: string };
    View: new (view: string) => { setMimeTypes(types: string): unknown } };
};
const route = "/documents/drive";
const scope = "https://www.googleapis.com/auth/drive.file";
let pickerLoad: Promise<void> | undefined;

function script(url: string) {
  return new Promise<void>((resolve, reject) => {
    const element = document.createElement("script");
    element.src = url;
    element.async = true;
    element.onload = () => resolve();
    element.onerror = () => { element.remove(); reject(new Error("Could not load Google Drive Picker.")); };
    document.head.append(element);
  });
}

function loadPicker() {
  pickerLoad ??= Promise.all([
    script("https://accounts.google.com/gsi/client"), script("https://apis.google.com/js/api.js"),
  ]).then(() => new Promise<void>((resolve, reject) => {
    const { gapi } = window as unknown as { gapi: { load: (name: string, options: {
      callback: () => void; onerror: () => void; ontimeout: () => void; timeout: number;
    }) => void } };
    const unavailable = () => reject(new Error("Could not start Google Drive Picker."));
    gapi.load("picker", { callback: resolve, onerror: unavailable, ontimeout: unavailable, timeout: 10000 });
  })).catch(error => { pickerLoad = undefined; throw error; });
  return pickerLoad;
}

export function DriveCollection({ api, onImport }: { api: Api; onImport: () => void }) {
  const [settings, setSettings] = useState<Settings>();
  const [opened, setOpened] = useState(false);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  async function setup() {
    setBusy(true);
    setError("");
    try {
      const config = await api<Settings | null>(route + "/picker");
      if (!config) throw new Error("Ask your FinTessera operator to configure Google Drive Picker.");
      await loadPicker();
      setSettings(config);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function importFile(fileId: string, token: string) {
    try {
      const result = await api<{ status: string }>(route + "/imports", json({ file_id: fileId, access_token: token }));
      setStatus(result.status === "unchanged" ? "This file version was already collected." : "File collected for document review.");
      setVersion(value => value + 1);
      onImport();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function choose() {
    if (!settings) return;
    setBusy(true);
    setStatus("");
    setError("");
    const { google } = window as unknown as { google: Google };
    const rejected = () => { setBusy(false); setError("Google Drive authorization was not granted."); };
    google.accounts.oauth2.initTokenClient({
      client_id: settings.client_id, scope, include_granted_scopes: false, error_callback: rejected,
      callback: response => {
        const token = response.access_token;
        if (!token) { rejected(); return; }
        const view = new google.picker.View(google.picker.ViewId.DOCS)
          .setMimeTypes("application/pdf,image/jpeg,image/png");
        new google.picker.PickerBuilder().setOAuthToken(token).setDeveloperKey(settings.api_key)
          .setAppId(settings.project_number).setOrigin(location.origin).addView(view)
          .setCallback(selection => {
            if (selection.action === "cancel") setBusy(false);
            if (selection.action === "picked") {
              const selected = selection.docs?.[0];
              if (selected) void importFile(selected.id, token);
              else rejected();
            }
          }).build().setVisible(true);
      },
    }).requestAccessToken();
  }

  return <details className="panel candidate" onToggle={event => setOpened(event.currentTarget.open)}>
    <summary className="disclosure-summary">Collect from Google Drive</summary>
    <p>Choose one PDF, JPEG, or PNG for review. Google authorizes access to the selected file.</p>
    <button type="button" className="button" disabled={busy} onClick={() => settings ? choose() : void setup()}>
      {settings ? "Choose a Drive file" : "Load Google Drive Picker"}
    </button>
    {status && <p role="status" className="notice">{status}</p>}
    {error && <p role="alert" className="notice error">{error}</p>}
    {opened && <Resource<Import[]> api={api} path={route + "/imports"} version={version}>{items => items.length > 0
      ? <ul>{items.map(item => <li key={item.file_id + ":" + item.version}>
        <code>{item.file_id}</code> · version {item.version} · <code>{item.review_id}</code></li>)}</ul>
      : <p className="empty">No Google Drive files collected.</p>}</Resource>}
  </details>;
}

