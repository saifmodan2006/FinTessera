# Authorized local document collection

Point `fintessera collect-local-documents ./approved-folder --limit 25` at a folder the workspace operator has authorized for intake. Set the normal FinTessera API origin and use a preparer credential. The command checks the tenant before reading source files. It accepts valid PDF, PNG and JPEG files up to 2 MiB at the top level. Source files stay in the selected folder.

The command looks up each SHA-256 fingerprint within the authenticated tenant before uploading. The JSON output includes the relative filename, fingerprint, review identifier and outcome. A second pass skips matching reviews. An uncertain request result can be resolved by rerunning the collection so it checks the fingerprint first.

Documents enter the existing review queue and require review before invoice draft preparation. The collection route uses the configured FinTessera document parser. A local scheduler can run the command periodically. Google Drive, email attachment intake and other cloud sources require separate integrations and scoped authorization.
