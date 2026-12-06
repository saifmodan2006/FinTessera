# FinTessera verification action

Use a runner with Node 22 or later and network access to your authorized FinTessera API. This action reads a single posted journal and compares its expected and actual hashes. The action emits a result without source documents or credential values.

When the FinTessera repository is checked out, add a step with uses: ./extensions/github-action. Provide origin, journal-id, and workspace-token as inputs. Set workspace-token from an Actions secret. Only a tenant-scoped reader credential is necessary.

This action is available from source. Its verification script can also run directly when FINTESSERA_ORIGIN, FINTESSERA_JOURNAL_ID, and FINTESSERA_TOKEN are set.
