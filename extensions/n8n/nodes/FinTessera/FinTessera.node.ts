import { NodeConnectionTypes, NodeOperationError } from "n8n-workflow";
import type {
  IDataObject, IExecuteFunctions, IHttpRequestOptions, INodeExecutionData, INodeType, INodeTypeDescription,
} from "n8n-workflow";

const OPERATIONS = [
  { name: "Compare Statement", value: "statement", action: "Compare a statement" },
  { name: "Get Bank Proposals", value: "bank", action: "Get bank reconciliation proposals" },
  { name: "Get Close Package", value: "close", action: "Get a prepared month-end package" },
  { name: "Get Exceptions", value: "exceptions", action: "Get unresolved exceptions" },
  { name: "Get Financial Report", value: "report", action: "Get the financial report" },
  { name: "Get Invoice Review", value: "invoice", action: "Get extracted invoice validation evidence" },
  { name: "Get Payable Aging", value: "payable", action: "Get payable aging" },
  { name: "Get Receivable Aging", value: "receivable", action: "Get receivable aging" },
  { name: "Upload Document for Review", value: "intake", action: "Upload a financial document for review" },
  { name: "Verify Posted Journal", value: "verify", action: "Verify accounting evidence" },
];

function apiOrigin(value: unknown): string {
  try {
    const url = new URL(String(value));
    const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if ((url.protocol === "https:" || (url.protocol === "http:" && loopback))
        && url.pathname === "/" && !url.search && !url.hash && !url.username && !url.password)
      return url.origin;
  } catch { /* Validate below. */ }
  throw new Error("Enter an HTTPS origin or a loopback HTTP origin for local development.");
}

function uuid(value: string): string {
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value))
    throw new Error("Enter a valid record UUID.");
  return value;
}

function dateString(value: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value))
    throw new Error("Enter a date in YYYY-MM-DD format.");
  return value;
}

async function requestOptions(context: IExecuteFunctions, index: number, operation: string): Promise<IHttpRequestOptions> {
  const read = (name: string) => String(context.getNodeParameter(name, index));
  switch (operation) {
    case "report": {
      const cutoff = read("through");
      return { url: "/reports", qs: cutoff ? { through: dateString(cutoff) } : {} };
    }
    case "exceptions":
      return { url: "/exceptions" };
    case "bank":
      return { url: "/bank/reconciliation-proposals", qs: { reference: read("reference"), tolerance_minor: 0 } };
    case "verify":
      return { url: `/journals/${uuid(read("identifier"))}/verification` };
    case "invoice":
      return { url: `/documents/reviews/${uuid(read("identifier"))}` };
    case "close":
      return { url: `/workflow-runs/${uuid(read("identifier"))}/close-package` };
    case "payable":
    case "receivable":
      return { url: "/invoices/aging", qs: {
        direction: operation === "payable" ? "purchase" : "sale", as_of: dateString(read("asOf")),
      } };
    case "statement": {
      const lines: unknown = context.getNodeParameter("statementLines", index);
      const parsed: unknown = typeof lines === "string" ? JSON.parse(lines) : lines;
      if (!Array.isArray(parsed) || parsed.length > 500) throw new Error("Supply an array of up to 500 statement items.");
      return { url: "/invoices/reconcile-statement", method: "POST", body: {
        party: read("party"), as_of: dateString(read("asOf")), direction: read("direction"),
        currency: "INR", lines: parsed,
      } };
    }
    case "intake": {
      const property = read("binaryProperty");
      const metadata = context.helpers.assertBinaryData(index, property);
      if (!["application/pdf", "image/jpeg", "image/png"].includes(metadata.mimeType))
        throw new Error("Supply a PDF, PNG or JPEG document.");
      const body = await context.helpers.getBinaryDataBuffer(index, property);
      if (body.length > 2 * 1024 * 1024) throw new Error("The document exceeds 2 MiB.");
      return { url: "/documents/reviews", method: "POST", body, headers: { "Content-Type": metadata.mimeType } };
    }
    default:
      throw new Error("Choose a supported FinTessera operation.");
  }
}

async function runRequest(context: IExecuteFunctions, origin: string, options: IHttpRequestOptions): Promise<IDataObject> {
  try {
    const value: IDataObject | IDataObject[] = await context.helpers.httpRequestWithAuthentication.call(context, "finTesseraApi",
      { ...options, url: origin + options.url, disableFollowRedirect: true, timeout: 30_000, encoding: "json" });
    return Array.isArray(value) ? { records: value } : value;
  } catch (issue) {
    const failure = issue as { statusCode?: number; httpCode?: string; response?: { status?: number } };
    const status = Number(failure.statusCode ?? failure.httpCode ?? failure.response?.status);
    const message = status === 401 || status === 403
      ? "Check the workspace credential and its role for this operation."
      : status === 404 ? "The record or operation is unavailable in this workspace and version."
      : status === 422 ? "Check the required fields and input formats."
      : "Check the FinTessera API origin and try again.";
    const code = Number.isInteger(status) && status >= 300 && status <= 599 ? ` (HTTP ${status})` : "";
    throw new Error(`FinTessera request failed${code}. ${message}`);
  }
}

export class FinTessera implements INodeType {
  description: INodeTypeDescription = {
    displayName: "FinTessera", name: "finTessera", icon: "file:FinTessera.svg", group: ["transform"], version: 1,
    description: "Prepare, reconcile and verify accounting evidence in FinTessera",
    defaults: { name: "FinTessera" },
    inputs: [NodeConnectionTypes.Main], outputs: [NodeConnectionTypes.Main],
    credentials: [{ name: "finTesseraApi", required: true }],
    properties: [
      { displayName: "Operation", name: "operation", type: "options", noDataExpression: true,
        options: OPERATIONS, default: "report" },
      { displayName: "Through Date", name: "through", type: "string", default: "", placeholder: "YYYY-MM-DD",
        displayOptions: { show: { operation: ["report"] } } },
      { displayName: "As Of Date", name: "asOf", type: "string", default: "", required: true, placeholder: "YYYY-MM-DD",
        displayOptions: { show: { operation: ["payable", "receivable", "statement"] } } },
      { displayName: "Bank Reference", name: "reference", type: "string", default: "", required: true,
        displayOptions: { show: { operation: ["bank"] } } },
      { displayName: "Record ID", name: "identifier", type: "string", default: "", required: true,
        displayOptions: { show: { operation: ["verify", "invoice", "close"] } } },
      { displayName: "Counterparty", name: "party", type: "string", default: "", required: true,
        displayOptions: { show: { operation: ["statement"] } } },
      { displayName: "Direction", name: "direction", type: "options", default: "purchase",
        options: [{ name: "Supplier", value: "purchase" }, { name: "Customer", value: "sale" }],
        displayOptions: { show: { operation: ["statement"] } } },
      { displayName: "Statement Lines", name: "statementLines", type: "json", default: "[]",
        description: "Array of invoice and outstanding_minor fields in INR paise",
        displayOptions: { show: { operation: ["statement"] } } },
      { displayName: "Binary Property", name: "binaryProperty", type: "string", default: "data", required: true,
        displayOptions: { show: { operation: ["intake"] } } },
    ],
  };

  async execute(this: IExecuteFunctions): Promise<INodeExecutionData[][]> {
    const credential = await this.getCredentials("finTesseraApi");
    let origin: string;
    try { origin = apiOrigin(credential.origin); }
    catch (issue) { throw new NodeOperationError(this.getNode(), (issue as Error).message); }
    const output: INodeExecutionData[] = [];
    const items = this.getInputData();
    for (let index = 0; index < items.length; index++) {
      try {
        const operation = String(this.getNodeParameter("operation", index));
        const options = await requestOptions(this, index, operation);
        output.push({ json: await runRequest(this, origin, options), pairedItem: { item: index } });
      } catch (issue) {
        const message = (issue as Error).message;
        if (!this.continueOnFail()) throw new NodeOperationError(this.getNode(), message, { itemIndex: index });
        output.push({ json: { error: message }, pairedItem: { item: index } });
      }
    }
    return [output];
  }
}
