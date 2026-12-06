import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { once } from "node:events";
import { createServer } from "node:http";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const run = promisify(execFile);
const journalId = "531fe959-f2d9-43c5-a67d-468fbc50214e";
const digest = "a".repeat(64);

test("verification requires matching journal identity and explicit SHA-256 digests", async t => {
  let payload = { status: "verified", journal: { id: journalId }, expected_digest: digest, observed_digest: digest };
  const server = createServer((request, response) => {
    assert.equal(request.url, `/journals/${journalId}/verification`);
    assert.equal(request.headers.authorization, "Bearer synthetic-reader");
    response.setHeader("Content-Type", "application/json");
    response.end(JSON.stringify(payload));
  }).listen(0, "127.0.0.1");
  t.after(() => server.close());
  await once(server, "listening");
  const env = { ...process.env, FINTESSERA_ORIGIN: `http://127.0.0.1:${server.address().port}`,
    FINTESSERA_JOURNAL_ID: journalId, FINTESSERA_TOKEN: "synthetic-reader" };
  const script = fileURLToPath(new URL("./verify.mjs", import.meta.url));
  const invoke = () => run(process.execPath, [script], { env });

  assert.match((await invoke()).stdout, /verification passed/);
  payload = { status: "verified", journal: { id: journalId } };
  await assert.rejects(invoke(), { code: 1 });
  payload.expected_digest = digest;
  payload.observed_digest = "b".repeat(64);
  await assert.rejects(invoke(), { code: 1 });
  payload.observed_digest = digest;
  payload.journal.id = "00000000-0000-0000-0000-000000000001";
  await assert.rejects(invoke(), { code: 1 });
});
