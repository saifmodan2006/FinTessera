export class FinTessera {
  #origin;
  #token;

  constructor({ origin = "http://127.0.0.1:8088", token }) {
    const url = new URL(origin);
    const isLoopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (!token || url.username || url.password || url.search || url.hash || url.pathname !== "/" ||
        (url.protocol !== "https:" && !(url.protocol === "http:" && isLoopback))) {
      throw new TypeError("Provide a workspace token and an HTTPS or loopback API origin");
    }
    this.#origin = url.origin;
    this.#token = token;
  }

  async #request(path, payload) {
    const headers = { Authorization: `Bearer ${this.#token}` };
    const options = { headers, redirect: "error", signal: AbortSignal.timeout(
      path === "/assistant/runs" && payload !== undefined ? 65000 : 10000
    ) };
    if (payload !== undefined) {
      options.method = "POST";
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(payload);
    }
    const response = await fetch(new URL(path, this.#origin), options);
    if (!response.ok) throw new Error(`FinTessera returned HTTP ${response.status}`);
    return response.json();
  }

  workspace() { return this.#request("/workspace"); }
  trialBalance(through) {
    const query = through ? `?${new URLSearchParams({ through })}` : "";
    return this.#request(`/reports${query}`);
  }
  reportEvidence(through) {
    const query = through ? `?${new URLSearchParams({ through })}` : "";
    return this.#request(`/reports/evidence${query}`);
  }
  cashFlow(start, end, policyVersion) {
    const query = new URLSearchParams({ start, end });
    if (policyVersion !== undefined) query.set("policy_version", String(policyVersion));
    return this.#request(`/reports/cash-flow?${query}`);
  }
  fixedAssets(through) {
    return this.#request(`/assets?${new URLSearchParams({ through })}`);
  }
  assetSchedule(assetId, through) {
    return this.#request(`/assets/${encodeURIComponent(assetId)}/schedule?${new URLSearchParams({ through })}`);
  }
  invoices() { return this.#request("/invoices"); }
  invoiceAging(direction, asOf) {
    return this.#request(`/invoices/aging?${new URLSearchParams({ direction, as_of: asOf })}`);
  }
  exceptions() { return this.#request("/exceptions"); }
  connectors() { return this.#request("/connectors"); }
  verifyMigration(comparison) { return this.#request("/migration/verify", comparison); }
  assistantProviders() { return this.#request("/assistant/providers"); }
  planChecks(task) { return this.#request("/assistant/runs", task); }
  runChecks(id) { return this.#request("/assistant/runs/" + encodeURIComponent(id) + "/execute", {}); }
  getCheckRun(id) { return this.#request("/assistant/runs/" + encodeURIComponent(id)); }
  workflowRuns() { return this.#request("/workflow-runs"); }
  workflowSchedules() { return this.#request("/workflow-schedules"); }
  quoteForeign(quote) { return this.#request("/fx/quote", quote); }
  evidence(journalId) { return this.#request("/journals/" + encodeURIComponent(journalId) + "/evidence-graph"); }
  simulate(proposal) { return this.#request("/simulate", proposal); }
  verify(journalId) { return this.#request(`/journals/${encodeURIComponent(journalId)}/verification`); }
}
