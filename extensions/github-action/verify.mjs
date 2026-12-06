import { FinTessera } from "../../packages/sdk/index.js";
const { FINTESSERA_ORIGIN, FINTESSERA_JOURNAL_ID, FINTESSERA_TOKEN } = process.env;

try {
  if (!FINTESSERA_ORIGIN || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(FINTESSERA_JOURNAL_ID ?? "")) {
    throw new Error("A valid origin and posted journal UUID are required");
  }
  const client = new FinTessera({origin: FINTESSERA_ORIGIN, token: FINTESSERA_TOKEN});
  const result = await client.verify(FINTESSERA_JOURNAL_ID);
  if (result.status !== "verified" || result.journal?.id !== FINTESSERA_JOURNAL_ID.toLowerCase() ||
      !/^[0-9a-f]{64}$/.test(result.expected_digest) || result.expected_digest !== result.observed_digest) {
    throw new Error("Journal readback did not match the approved proposal");
  }
  console.log("FinTessera journal verification passed.");
} catch (error) {
  console.error(error instanceof Error ? error.message : "Verification failed");
  process.exitCode = 1;
}
