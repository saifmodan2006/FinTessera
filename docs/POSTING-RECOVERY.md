# Posting recovery and source evidence

Open a journal draft or approval and select **Check posting recovery**. The reader endpoint `GET /runs/{id}/recovery` checks the saved journal, posting digest, approval window and current accounting dependencies. It returns the persisted journal identifier when one exists. An expired approval requires a separate approver. A closed period, changed proposal or stale allocation requires a human to review the source and prepare a supported correction.

A verified journal with matching readback is already on the books. A missing journal or disagreement between persisted states calls for investigation. The check does not issue an approval token or try a write. Source and journal evidence show field observations, reviewer-corrected values, original invoices for credit notes, reversals, and reconciliation records where available.
