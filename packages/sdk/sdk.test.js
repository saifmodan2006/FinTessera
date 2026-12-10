import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import test from "node:test";
import { FinTessera } from "./index.js";

test("requests carry scoped auth and encode inputs", async t => {
  const requests = [];
  const server = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    requests.push([req.method, req.url, req.headers.authorization, Buffer.concat(chunks).toString()]);
    res.setHeader("Content-Type", "application/json");
    res.end("{}");
  }).listen(0, "127.0.0.1");
  t.after(() => server.close());
  await once(server, "listening");
  const sdk = new FinTessera({ origin: `http://127.0.0.1:${server.address().port}`, token: "fixture" });
  await sdk.workspace();
  await sdk.trialBalance("2026-07-08");
  await sdk.simulate({ booked:"2026-07-08" });
  await sdk.verify("abc/def");
  await sdk.workflowSchedules();
  await sdk.quoteForeign({ booked:"2026-07-08", currency:"USD", amount:"1.00" });
  await sdk.assistantProviders();
  await sdk.planChecks({ request: "Check trial balance" });
  await sdk.runChecks("example/id");
  await sdk.reportEvidence("2026-07-08");
  await sdk.reportEvidence();
  await sdk.connectors();
  await sdk.invoiceAging("purchase", "2026-07-08");
  await sdk.cashFlow("2026-07-01", "2026-07-31", 2);
  assert.deepEqual(requests.map(item => item.slice(0, 3)), [
    ["GET", "/workspace", "Bearer fixture"], ["GET", "/reports?through=2026-07-08", "Bearer fixture"],
    ["POST", "/simulate", "Bearer fixture"], ["GET", "/journals/abc%2Fdef/verification", "Bearer fixture"],
    ["GET", "/workflow-schedules", "Bearer fixture"], ["POST", "/fx/quote", "Bearer fixture"],
    ["GET", "/assistant/providers", "Bearer fixture"], ["POST", "/assistant/runs", "Bearer fixture"],
    ["POST", "/assistant/runs/example%2Fid/execute", "Bearer fixture"],
    ["GET", "/reports/evidence?through=2026-07-08", "Bearer fixture"],
    ["GET", "/reports/evidence", "Bearer fixture"], ["GET", "/connectors", "Bearer fixture"],
    ["GET", "/invoices/aging?direction=purchase&as_of=2026-07-08", "Bearer fixture"],
    ["GET", "/reports/cash-flow?start=2026-07-01&end=2026-07-31&policy_version=2", "Bearer fixture"],
  ]);
  assert.deepEqual(JSON.parse(requests[2][3]), { booked:"2026-07-08" });
});

test("rejects cleartext network origins and URL credentials", () => {
  assert.throws(() => new FinTessera({ origin: "http://example.test", token: "fixture" }), TypeError);
  assert.throws(() => new FinTessera({ origin: "https://example:password@example.test", token: "fixture" }), TypeError);
});

test("reads real synthetic books when explicitly configured", {
  skip: !process.env.FINTESSERA_SDK_SMOKE,
}, async () => {
  const sdk = new FinTessera({ origin: process.env.FINTESSERA_SDK_SMOKE, token: "ledger-reader" });
  assert.equal((await sdk.workspace()).synthetic, true);
  const report = await sdk.trialBalance("2026-07-06");
  assert.equal(report.debits, 5_445_000);
  assert.equal(report.credits, report.debits);
  const provenance = await sdk.reportEvidence("2026-07-06");
  assert.deepEqual(provenance.totals, report);
  assert.equal(provenance.truncated, false);
  assert.equal(provenance.contributions.reduce((sum, row) => sum + row.debit_minor, 0), report.debits);
  const trace = await sdk.evidence(provenance.contributions[0].journal);
  assert.ok(trace.nodes.some(node => node.kind === "verification"));
  assert.ok((await sdk.connectors()).some(connector => connector.id === "local"));
  const simulation = await sdk.simulate({ booked: "2026-07-08", memo: "SDK preview", currency: "INR",
    lines: [{ account: "5000", debit: 125045 }, { account: "2000", credit: 125045 }] });
  assert.equal(simulation.profit_change, -125045);
});
