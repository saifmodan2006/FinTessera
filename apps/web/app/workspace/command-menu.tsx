"use client";

import { useEffect, useRef, useState } from "react";
import { Search } from "lucide-react";

export function CommandMenu({ views, go }: { views: readonly string[]; go: (view: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState("");
  const matches = views.filter(name => name.toLowerCase().includes(filter.trim().toLowerCase()));

  function open() {
    if (dialog.current?.open) return;
    setFilter("");
    dialog.current?.showModal();
    search.current?.focus();
  }

  useEffect(() => {
    function keydown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        open();
      }
    }
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  }, []);

  function select(view: string) {
    dialog.current?.close();
    go(view);
  }

  return <>
    <button className="button command-button" type="button" aria-label="Find a page" aria-keyshortcuts="Control+K Meta+K" title="Find a page (Ctrl K or Command K)" onClick={open}>
      <Search size={16} aria-hidden /> <span>Find a page</span>
    </button>
    <dialog ref={dialog} className="command-menu" aria-labelledby="command-title">
      <div className="panel-heading"><h2 id="command-title">Find a workspace page</h2>
        <button className="button" type="button" onClick={() => dialog.current?.close()}>Close</button></div>
      <label>Page name<input ref={search} type="search" value={filter}
        onChange={event => setFilter(event.target.value)}
        onKeyDown={event => { if (event.key === "Enter" && matches.length) { event.preventDefault(); select(matches[0]); } }} /></label>
      <ul>{matches.map(view => <li key={view}>
        <button type="button" className="text-button" onClick={() => select(view)}>{view}</button>
      </li>)}</ul>
      {!matches.length && <p className="muted" role="status">No pages match that name.</p>}
    </dialog>
  </>;
}
