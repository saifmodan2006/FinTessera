# Organization portfolios

An organization groups separate company workspaces. Each workspace keeps its established ledger, accounting periods, credentials and audit history. Existing private workspaces enter the migration as individual organizations. The synthetic demo continues with its existing credentials.

The database operator can provision a firm and open two company workspaces. Substitute the IDs returned by each command.

```sh
fintessera organization create "Example Accounting Firm"
fintessera init "Firm workspace" --organization ORGANIZATION_ID --managed --start 2026-04-01 --end 2027-03-31
fintessera init "Client workspace" --organization ORGANIZATION_ID --managed --start 2026-04-01 --end 2027-03-31
fintessera member enroll HOME_WORKSPACE_ID example-accountant --role accountant
fintessera organization grant-read HOME_WORKSPACE_ID example-accountant CLIENT_WORKSPACE_ID
```

The member signs in to the home company and selects a client in the workspace's **Company** picker. The home company retains its assigned roles. A portfolio selection gives access to the selected company's financial reads, evidence and CSV exports. Each request checks the originating browser session and current grant. The application scopes the reads and exports on the server. A membership or administrator role in the home company alone grants no access to another company.

An authenticated browser session can also discover its portfolio with `GET /workspace/portfolio`. Send `X-FinTessera-Company: CLIENT_WORKSPACE_ID` on a subsequent GET to use a granted company. API credentials, legacy tokens, MCP, connectors and background workflows keep their original company scopes.

The database operator can review onboarding and grant changes and revoke a specific grant.

```sh
fintessera organization history ORGANIZATION_ID
fintessera organization revoke-read HOME_WORKSPACE_ID example-accountant CLIENT_WORKSPACE_ID
```

Revocation takes effect on subsequent requests. For revocation of the underlying sign-in, use the existing member controls. Company enrollment for preparation or approval uses separate company credentials and the existing independent approval rules.

## Invite a company member

The database operator can issue a one-time enrollment code for a specific member and company role. Deliver the code through an authorized private channel. The recipient selects **Accept a company invitation** on the workspace sign-in screen and sets a password. The code expires after 24 hours and the operator can revoke it before use.

```sh
fintessera invitation issue WORKSPACE_ID example-reviewer --role reviewer
fintessera invitation revoke WORKSPACE_ID example-reviewer
```

## Delegate organization administration

The database operator can delegate management of read grants to an enabled member with the company administrator role.

```sh
fintessera organization delegate-admin WORKSPACE_ID example-administrator
fintessera organization revoke-admin WORKSPACE_ID example-administrator
```

The member can open **Organization** to view company names, grant or revoke other members' client reads, and inspect organization audit history. Delegation grants administrative metadata access. Accountant, approval and posting permissions still follow the existing company membership. The administrator's own financial access uses independent grants.

Organization-wide service identities, delegated client onboarding, delegated invitations and consolidation remain open.
