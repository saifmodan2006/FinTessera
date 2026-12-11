# Collect selected files from Google Drive

FinTessera can open Google Picker in the Documents workspace. A preparer selects one PDF, JPEG, or PNG up to 2 MiB. FinTessera uses the short-lived Google OAuth token with the selected-file scope and downloads only the selected file. It validates the Google client and scope, file version, download permission, size and signature before sending the document to the existing isolated intake parser.

An operator enables the Drive and Picker APIs in a Google Cloud project, registers the exact FinTessera browser origin on a web OAuth client, and creates a browser API key restricted to that origin and the Picker API. Set `FINTESSERA_DRIVE_CLIENT_ID`, `FINTESSERA_DRIVE_PICKER_KEY` and `FINTESSERA_DRIVE_PROJECT_NUMBER` on the API service. For OAuth test mode, add only explicitly authorized synthetic test accounts. [Google Picker setup](https://developers.google.com/workspace/drive/picker/guides/web-picker) · [Google Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Open **Documents → Collect from Google Drive**. Load the Picker, choose a file, and open its review in the normal document intake queue. Re-selecting the same Google file version verifies access and returns the existing review. A later version is imported with a new provenance entry. Byte-identical content reuses the company’s review. The history records the provider file and version, content hash and review ID.

Expire or revoke access through the Google Account application-access controls. FinTessera keeps no refresh token. Authorization is checked before reusing a recorded version. A revoked grant stops new collection and previous reviews remain in the company’s books. If Google reports an interruption during download, retry the file. Temporary provider failures get one automatic retry.

The included HTTP contract tests use synthetic credentials and responses. A live authorized Picker run still requires a configured project and test account. Folder synchronization, automatic background collection and the Gmail, OneDrive and Outlook providers remain open.

