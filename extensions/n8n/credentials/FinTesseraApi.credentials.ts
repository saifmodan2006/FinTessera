import type { IAuthenticateGeneric, ICredentialType, INodeProperties } from "n8n-workflow";

export class FinTesseraApi implements ICredentialType {
  name = "finTesseraApi";
  displayName = "FinTessera API";
  documentationUrl = "https://github.com/saifmodan2006/FinTessera/tree/main/extensions/n8n";
  properties: INodeProperties[] = [
    { displayName: "API Origin", name: "origin", type: "string", default: "http://127.0.0.1:8088",
      required: true, description: "HTTPS origin of your FinTessera workspace API" },
    { displayName: "Workspace Credential", name: "credential", type: "string", default: "",
      required: true, typeOptions: { password: true } },
  ];
  authenticate: IAuthenticateGeneric = {
    type: "generic",
    properties: { headers: { Authorization: '=Bearer {{$credentials.credential}}' } },
  };
}
