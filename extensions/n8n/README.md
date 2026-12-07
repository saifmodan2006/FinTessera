# FinTessera for self-hosted n8n

The `n8n-nodes-fintessera` community node uses the FinTessera API for financial reports, payable and receivable aging, bank proposals, supplier and customer statement comparison, exceptions, invoice extraction review, posted journal verification, and retrieval of prepared month-end packages. Document upload creates an intake review for a preparer. Posting and financial approvals stay in the authenticated FinTessera workspace.

## Install from source

From the repository root:

```sh
npm ci --prefix extensions/n8n
npm pack ./extensions/n8n
mkdir -p ~/.n8n/nodes
cd ~/.n8n/nodes
npm install /absolute/path/to/n8n-nodes-fintessera-0.1.0.tgz
```

Restart n8n, then add a **FinTessera API** credential with the API origin and a FinTessera workspace credential. Use HTTPS for a remote FinTessera installation. HTTP is supported on loopback for local development. The packages use the self-hosted n8n community node installation process. [n8n installation instructions](https://docs.n8n.io/integrations/community-nodes/installation/manual-install/)

Use a reader credential for reports, statements and evidence, and a separate preparer credential for uploading a PDF, PNG or JPEG. Uploads are limited to 2 MiB. Use a single calendar date in `YYYY-MM-DD` format. Statement amounts use integer INR paise. List results preserve the endpoint's scope and appear in a `records` array. The current endpoints used by this node have no pagination cursor.

Import a workflow from [examples](examples/), assign your reader credential, and run it. For the journal readback example, enter a posted journal UUID from FinTessera before running it. The sample statement is intentionally unmatched in the synthetic workspace. The dated close-package and grouped bank operations require FinTessera source containing those workflows.
