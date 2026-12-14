import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

async function demo(page: Page) {
  await page.goto("/workspace?demo=1");
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
  await expect(page.getByText("Operating bank", { exact: true })).toBeVisible();
}

test("keeps Drive collection optional and shows setup status", async ({page}) => {
  await demo(page);
  await page.getByRole("link", {name:"Documents", exact:true}).click();
  await page.getByText("Collect from Google Drive", {exact:true}).click();
  await expect(page.getByText("No Google Drive files collected.", {exact:true})).toBeVisible();
  await page.getByRole("button", {name:"Load Google Drive Picker"}).click();
  await expect(page.getByRole("alert").filter({hasText:"configure Google Drive Picker"})).toBeVisible();
});

test("reviews Stripe payout transactions on desktop, tablet and mobile", async ({page}, testInfo) => {
  await demo(page);
  await page.getByRole("link", {name:"Bank reconciliation", exact:true}).click();
  const panel = page.getByRole("region", {name:"Stripe payout", exact:true});
  await panel.getByLabel("Itemized Stripe CSV").fill([
    "automatic_payout_id,balance_transaction_id,currency,reporting_category,gross,fee,net,order_id",
    "po_browser,txn_receipt,inr,charge,10000,250,9750,order_example",
    "po_browser,txn_refund,inr,refund,-1000,0,-1000,",
  ].join("\n"));
  await panel.getByRole("button", {name:"Review payout", exact:true}).click();
  await expect(panel.getByRole("status")).toHaveText(/po_browser.*₹8,750.00.*pending/);
  await expect(panel.getByRole("row", {name:/txn_refund.*Missing/})).toBeVisible();
  await expect(panel.getByRole("button", {name:"Confirm payout match"})).toHaveCount(0);
  for (const width of [1440, 820, 390]) {
    await page.setViewportSize({width, height:900});
    const overflow = await page.evaluate(() => ({
      width: document.documentElement.scrollWidth,
      elements: Array.from(document.querySelectorAll("main *"))
        .filter(node => node.getBoundingClientRect().right > innerWidth)
        .slice(0, 12).map(node => node.tagName + "." + node.className),
    }));
    expect(overflow.width, overflow.elements.join(", ")).toBeLessThanOrEqual(width);
    const audit = await new AxeBuilder({page}).include("#main-content").analyze();
    expect(audit.violations).toEqual([]);
    await panel.screenshot({path:testInfo.outputPath(`stripe-payout-${width}.png`)});
  }
});

test("reviews Shopify order totals without counting continuation rows twice", async ({page}, testInfo) => {
  await demo(page);
  await page.getByRole("link", {name:"Invoices", exact:true}).click();
  await page.getByText("Shopify order review", {exact:true}).click();
  await page.getByLabel("Shopify orders CSV").fill([
    "Name,Currency,Financial Status,Subtotal,Shipping,Taxes,Total,Discount Amount,Lineitem quantity,Lineitem SKU",
    "#1001,INR,paid,900,50,50,1000,100,1,SKU-01",
    "#1001,,,,,,,,2,SKU-02",
  ].join("\n"));
  await page.getByRole("button", {name:"Review orders", exact:true}).click();
  await expect(page.getByText("1 order · ₹1,000.00", {exact:true})).toBeVisible();
  await page.getByText("#1001 · ₹1,000.00 · missing invoice", {exact:true}).click();
  await expect(page.getByText("2 × SKU-02", {exact:true})).toBeVisible();
  await page.setViewportSize({width:390, height:844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({path:testInfo.outputPath("shopify-order-mobile.png"), fullPage:true});
});

test("opens new accounting modules with visible company evidence", async ({page}, testInfo) => {
  await demo(page);
  const preparer = { Authorization: "Bearer paper-and-ink" };
  const approver = { Authorization: "Bearer second-pair-of-eyes" };
  const save = async (route: string, data: unknown, headers = preparer) => {
    const response = await page.request.post("/api/books" + route, {data, headers});
    expect([201, 409]).toContain(response.status());
  };
  await save("/assets/categories", {code:"browser-equipment", name:"Browser equipment", cost:"1521",
    accumulated:"1592", depreciation:"5121", disposal_loss:"5122", disposal_gain:"4121"});
  await save("/assets", {reference:"BROWSER-ASSET-1", name:"Browser lathe", category:"browser-equipment",
    acquired:"2026-09-01", available:"2026-09-01", cost_minor:12000000, residual_minor:1200000,
    life_years:5, method:"straight_line", location:"Browser workshop"});
  await save("/inventory/products", {sku:"browser-stock", name:"Browser stock", unit:"each", quantity_digits:0,
    control:"1321", cogs:"5221", variance:"5222"});
  await save("/accounting-cases", {category:"bank", severity:"medium", title:"Browser evidence review",
    period_start:"2026-09-01", period_end:"2026-09-30", sources:[{kind:"bank", reference:"bank-018"}], notes:"Verify the bank source."});
  await save("/fx/rates", {booked:"2026-09-01", currency:"USD", inr_per_unit:"82", source:"Browser synthetic rate"}, approver);
  await save("/bank/foreign/import", {rows:[{booked:"2026-09-01", currency:"USD", direction:"credit",
    reference:"browser-foreign-bank", amount:"39.00"}]});
  await page.getByRole("link", {name:"Fixed assets", exact:true}).click();
  await page.getByLabel("Through date").fill("2026-09-30");
  await expect(page.getByRole("row", {name:/Browser lathe/})).toBeVisible();
  await page.getByRole("button", {name:"Inspect BROWSER-ASSET-1"}).click();
  await expect(page.getByText(/Unposted depreciation/)).toBeVisible();
  await page.screenshot({path:testInfo.outputPath("fixed-assets-desktop.png"), fullPage:true});
  await page.getByRole("link", {name:"Foreign bank", exact:true}).click();
  await page.getByLabel("Start date").fill("2026-09-01");
  await page.getByLabel("End date").fill("2026-09-30");
  await page.getByRole("button", {name:"Show foreign activity"}).click();
  await expect(page.getByText(/browser-foreign-bank.*USD 39.00/)).toBeVisible();
  await page.getByRole("link", {name:"Exceptions", exact:true}).click();
  await page.getByRole("button", {name:"Browser evidence review", exact:true}).click();
  await expect(page.getByText("Verify the bank source.", {exact:true})).toBeVisible();
  await page.getByRole("link", {name:"Inventory", exact:true}).click();
  await page.getByLabel("Through date").fill("2026-09-30");
  await expect(page.getByRole("row", {name:/browser-stock.*Browser stock/})).toBeVisible();
  await page.setViewportSize({width:390, height:844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const audit = await new AxeBuilder({page}).include("#main-content").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(audit.violations).toEqual([]);
  await page.screenshot({path:testInfo.outputPath("inventory-mobile.png"), fullPage:true});
});

test("managed company switching applies the selected ledger scope", async ({ page }, testInfo) => {
  const raw = process.env.FINTESSERA_BROWSER_PORTFOLIO;
  test.skip(!raw, "Requires the isolated managed portfolio fixture");
  const fixture = JSON.parse(raw!);
  await page.goto("/workspace");
  await page.getByLabel("Workspace ID").fill(fixture.workspace);
  await page.getByLabel("Username").fill(fixture.username);
  await page.getByLabel("Password", { exact: true }).fill(fixture.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Portfolio tasks" })).toBeVisible();
  const picker = page.getByLabel("Company", { exact: true });
  await expect(picker).toHaveValue(fixture.workspace);
  await picker.selectOption(fixture.client_company);
  await expect(page.getByText("You have read-only access to Synthetic client books.")).toBeVisible();
  await expect(picker).toHaveValue(fixture.client_company);
  await page.screenshot({ path: testInfo.outputPath("company-portfolio-desktop.png"), fullPage: true });
  await picker.selectOption(fixture.workspace);
  await expect(page.getByText("You have read-only access to Synthetic client books.")).toHaveCount(0);
});

test("cash flow and budget reports render posted evidence at tablet and mobile sizes", async ({ page }, testInfo) => {
  await demo(page);
  const authenticated = { Authorization: "Bearer paper-and-ink" };
  const existing = await page.request.get("/api/books/reports/cash-flow/policies", { headers: authenticated });
  if ((await existing.json()).length === 0) {
    const saved = await page.request.put("/api/books/reports/cash-flow/policies", { headers: authenticated,
      data: { expected_version: 0, rules: {cash_accounts: ["1000"], account_activity: {
        "1100": "operating", "2000": "operating", "3000": "financing", "5000": "operating",
      }} } });
    expect(saved.status()).toBe(201);
  }
  const budget = await page.request.put("/api/books/planning/budgets/browser-plan", {headers: authenticated,
    data: { expected_version: 0, definition: {title: "Browser budget fixture", year_start: "2026-04-01",
      granularity: "monthly", lines: [{account: "4000", month: 4, amount_minor: 2000000}]} } });
  expect([201, 409]).toContain(budget.status());

  await page.getByRole("link", { name: "Cash flow", exact: true }).click();
  await page.getByLabel("Start date", { exact: true }).fill("2026-07-01");
  await page.getByLabel("End date", { exact: true }).fill("2026-07-31");
  await page.getByRole("button", { name: "Run cash flow report" }).click();
  await expect(page.getByRole("row", { name: /Opening cash.*25,000.00/ })).toBeVisible();
  await page.getByText(/Opening balance \(1\)/).click();
  await page.getByRole("button", { name: /^Inspect journal / }).last().click();
  await expect(page.getByText("Opening bank balance", { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 800, height: 1024 });
  const axe = () => new AxeBuilder({ page }).include("#main-content")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect((await axe()).violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("cash-flow-tablet.png"), fullPage: true });

  await page.getByRole("button", { name: "Workspace menu" }).click();
  await page.getByRole("link", { name: "Planning", exact: true }).click();
  await page.getByLabel("Fiscal month").selectOption("4");
  await page.getByRole("button", { name: "Compare budget and actuals" }).click();
  await expect(page.getByRole("row", { name: /4000.*Sales revenue/ })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  expect((await axe()).violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("planning-mobile.png"), fullPage: true });
});

test("approves, posts and downloads evidence from real services", async ({ page }) => {
  await demo(page);
  await page.getByRole("link", { name: "Upload invoice" }).click();
  const number = `E2E-${Date.now()}`;
  const file = { name: "invoice.json", mimeType:"application/json", buffer: Buffer.from(JSON.stringify({
    direction: "purchase", number, party: "Copper Finch Studio", booked: "2026-07-08", currency: "INR", total: "47.52"
  })) };
  await page.getByLabel("Invoice file").setInputFiles(file);
  await page.getByRole("button", { name: "Prepare draft" }).click();
  await expect(page.getByRole("heading", { name: `Purchase invoice ${number}` })).toBeVisible();
  await page.getByRole("button", { name: "Simulate posting" }).click();
  await expect(page.getByText("Debits and credits balance")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve reviewed entry" })).toHaveCount(0);

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByLabel("Workspace credential").fill("second-pair-of-eyes");
  await page.getByRole("button", { name: "Open workspace" }).click();
  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  await page.getByRole("row", { name: new RegExp(number) }).getByRole("button", { name: "Review" }).click();
  await page.getByRole("button", { name: "Simulate posting" }).click();
  await page.getByRole("button", { name: "Approve reviewed entry" }).click();
  await page.getByRole("button", { name: "Post approved journal" }).click();
  await expect(page.getByRole("status")).toHaveText("Posted and verified against the approved entry.");
  await page.getByRole("link", {name:"General ledger", exact: true}).click();
  const detail = page.locator("details").filter({ hasText: number });
  await detail.locator(":scope > summary").click();
  const downloaded = page.waitForEvent("download");
  await detail.getByRole("button", {name:"Download verification"}).click();
  expect((await downloaded).suggestedFilename()).toMatch(/^verification-.*\.json$/);
});

test("prepares a supplier advance in the accessible invoice workspace", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await demo(page);
  await page.getByRole("button", { name: "Workspace menu" }).click();
  await page.getByRole("link", { name: "Invoices", exact: true }).click();
  const register = page.getByRole("region", { name: "Advances and credit notes" });
  await register.getByText("Prepare a credit register draft").click();
  await expect(register.getByLabel("Action")).toHaveValue("advance");
  await register.getByLabel("Counterparty").fill("Browser Credit Supplier");
  await register.getByLabel("Reference").fill(`WEB-ADV-${Date.now()}`);
  await register.getByLabel("Credit posting date").fill("2026-07-22");
  await register.getByLabel("Credit in INR").fill("60.00");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const audit = await new AxeBuilder({ page }).include("#main-content")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(audit.violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("advance-draft-mobile.png"), fullPage: true });
  await register.getByRole("button", { name: "Prepare draft" }).click();
  await expect(page.getByRole("heading", { name: /^Advance WEB-ADV-/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve reviewed entry" })).toHaveCount(0);
});

test("prepares and downloads a dated close packet on mobile", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await demo(page);
  await page.getByRole("button", { name: "Workspace menu" }).click();
  await page.getByRole("link", { name: "Workflows", exact: true }).click();
  const identifier = `browser-close-${Date.now()}`;
  await page.getByLabel("Identifier").fill(identifier);
  await page.getByLabel("Workflow title").fill("Browser July close");
  await page.getByLabel("Step type").selectOption("month_end_packet");
  await page.getByLabel("Accounting month").fill("2026-07");
  await page.getByLabel("Supporting evidence JSON (optional)").fill(JSON.stringify({
    expected_invoices: [{ direction: "sale", party: "Browser Customer", number: "BROWSER-MISSING", booked: "2026-07-31" }],
  }));
  await page.getByRole("button", { name: "Add step", exact: true }).click();
  await page.getByRole("button", { name: "Save version" }).click();
  const version = page.getByRole("region", { name: "Saved versions" }).getByRole("listitem").filter({ hasText: identifier });
  await version.getByRole("button", { name: "Start workflow" }).click();
  const run = page.getByRole("region", { name: "Execution history" }).getByRole("listitem").filter({ hasText: identifier });
  await run.getByRole("button", { name: "Run next step" }).click();
  await run.getByRole("button", { name: "Inspect close package" }).click();
  const close = page.getByRole("region", { name: "Close preparation package" });
  await expect(close.getByRole("heading")).toContainText("2026-07-31");
  await expect(close.getByText("Awaiting review", { exact: true })).toBeVisible();
  await expect(close.getByText("Missing expected invoices", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const audit = await new AxeBuilder({ page }).include("#main-content")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(audit.violations).toEqual([]);
  await close.screenshot({ path: testInfo.outputPath("close-package-mobile.png") });
  const received = page.waitForEvent("download");
  await close.getByRole("button", { name: "Download close package" }).click();
  const download = await received;
  const packet = JSON.parse(await readFile(await download.path(), "utf8"));
  expect(packet.packet.trial_balance.debits).toBe(packet.packet.trial_balance.credits);
  expect(packet.packet.snapshot_sha256).toMatch(/^[a-f0-9]{64}$/);
  expect(packet.packet.supporting_checks.expected_invoices[0].status).toBe("missing");
});

test("desktop, tablet and mobile layouts with accessibility checks", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1024 });
  await page.goto("/");
  await expect(page.getByRole("heading", {level:1})).toContainText("to verified ledger");
  const homeAudit = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(homeAudit.violations).toEqual([]);
  await page.screenshot({path:testInfo.outputPath("home-desktop.png"), fullPage:true});

  for (const viewport of [{width:1440,height:1024}, {width:820,height:1180}, {width:390,height:844}]) {
    await page.setViewportSize(viewport);
    await demo(page);
    await expect(page.getByRole("heading", {name:"Recent journals"})).toBeVisible();
    await expect(page.getByRole("row").nth(1)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
    const audit = await new AxeBuilder({ page }).withTags(["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]).analyze();
    expect(audit.violations).toEqual([]);
    await page.screenshot({path:testInfo.outputPath(`workspace-${viewport.width}.png`), fullPage:true});
  }
  const menu = page.getByRole("button", { name: "Workspace menu" });
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await menu.click();
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Reports", exact: true })).toBeVisible();
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await demo(page);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", {name:"Skip to content"})).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
});


test("reviews agents, integration status, and normalized GST evidence", async ({ page }, testInfo) => {
  await demo(page);
  await page.getByRole("link", { name: "Agents", exact: true }).click();
  await page.getByRole("button", { name: "Run audit" }).click();
  await expect(page.getByRole("status")).toContainText("Completed audit.");
  await expect(page.getByText("0 model calls")).toBeVisible();
  await page.getByRole("link", { name: "Integrations", exact: true }).click();
  await expect(page.getByText("HTTP contract fixtures only")).toBeVisible();
  await page.getByRole("link", { name: "GST reconciliation", exact: true }).click();
  await page.getByLabel("Normalized JSON extract").setInputFiles("public/gstr2b-comparison.json");
  await page.getByRole("button", { name: "Compare records" }).click();
  await expect(page.getByRole("status")).toHaveText("1 matched · 1 for review");
  await expect(page.getByRole("row", { name: /SYN-282/ })).toContainText("Discrepancy");
  await page.getByRole("link", { name: "Bank reconciliation", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Suggested matches" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Unidentified card settlement/ })).toBeVisible();
  await page.screenshot({path:testInfo.outputPath("bank-reconciliation.png"), fullPage:true});
});

test("plans and runs accounting checks and reopens the saved evidence", async ({ page }, testInfo) => {
  await demo(page);
  await page.getByRole("link", { name: "Agents", exact: true }).click();
  const request = "Review the trial balance and outstanding customer payments.";
  await page.getByLabel("What would you like to check?").fill(request);
  await page.getByRole("button", { name: "Propose checks" }).click();
  await expect(page.getByRole("heading", { name: "Execution plan" })).toBeVisible();
  await expect(page.getByText("accounts receivable", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Run approved checks" }).click();
  await page.getByText("audit findings", { exact: false }).click();
  await expect(page.locator("details[open]")).toContainText('"balanced": true');
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await page.getByRole("link", { name: "Agents", exact: true }).click();
  await page.getByRole("button", { name: request, exact: true }).first().click();
  await expect(page.getByText("audit findings", { exact: false })).toBeVisible();
  await page.getByText("audit findings", { exact: false }).click();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: testInfo.outputPath("accounting-assistant.png"), fullPage: true });
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await page.getByText("Report evidence", { exact: true }).click();
  await page.getByRole("button", { name: "Trace journal" }).first().click();
  await expect(page.getByRole("region", { name: "Selected journal evidence" })).toContainText("Source evidence");
});


test("reviews PDF evidence, posts a partial payment, and saves workflow checkpoints", async ({ page }, testInfo) => {
  await demo(page);
  await page.getByRole("link", { name: "Documents", exact: true }).click();
  const id = "REV-" + Date.now().toString();
  const pdf = await readFile("../../fixtures/invoice-layout.pdf");
  const content = Buffer.from(pdf.toString("latin1").replace("REV-0000000000000", id), "latin1");
  await page.getByLabel("Invoice file").setInputFiles({name: "invoice.pdf", mimeType: "application/pdf", buffer: content});
  await page.getByRole("button", {name:"Extract invoice"}).click();
  await expect(page.getByRole("heading", {name:"Review invoice extraction"})).toBeVisible();
  await expect(page.getByLabel("Invoice number")).toHaveValue(id);
  await expect(page.getByLabel("Invoice total")).toHaveValue("236.00");
  await page.getByLabel("Invoice direction").selectOption("purchase");
  await expect(page.getByLabel("Counterparty")).toHaveValue("Copper Finch Studio");
  const agingSupplier = `Synthetic Supplier ${id}`;
  await page.getByLabel("Counterparty").fill(agingSupplier);
  await page.getByLabel("Due date (optional)").fill("2026-07-10");
  const reviewAudit = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(reviewAudit.violations).toEqual([]);
  await page.screenshot({path:testInfo.outputPath("document-review.png"), fullPage:true});
  await page.getByRole("button", {name:"Prepare reviewed draft"}).click();
  await expect(page.getByRole("heading", {name:"Purchase invoice " + id})).toBeVisible();

  async function signIn(token: string) {
    await page.getByRole("button", {name:"Sign out"}).click();
    await page.getByLabel("Workspace credential").fill(token);
    await page.getByRole("button", {name:"Open workspace"}).click();
  }
  async function post(label: string) {
    await page.getByRole("link", {name:"Approvals", exact:true}).click();
    await page.getByRole("row", {name:new RegExp(label)}).getByRole("button", {name:"Review"}).click();
    await page.getByRole("button", {name:"Simulate posting"}).click();
    await expect(page.getByRole("columnheader", {name:"Before"})).toBeVisible();
    await page.getByRole("button", {name:"Approve reviewed entry"}).click();
    await page.getByRole("button", {name:"Post approved journal"}).click();
    await expect(page.getByRole("status")).toContainText("Posted and verified");
  }
  await signIn("second-pair-of-eyes");
  await post("Purchase invoice " + id);
  await signIn("paper-and-ink");
  await page.getByRole("link", {name:"Invoices", exact:true}).click();
  await page.getByRole("row", {name:new RegExp(id)}).getByRole("button", {name:"Allocate payment"}).click();
  await page.getByLabel("Payment reference").fill(id);
  await page.getByLabel("Posting date", {exact:true}).fill("2026-07-12");
  await page.getByLabel("Amount in INR", {exact:true}).fill("36.00");
  await page.getByRole("button", {name:"Prepare allocation draft"}).click();
  await signIn("second-pair-of-eyes");
  await post("Payment for " + id);
  await page.getByRole("link", {name:"Invoices", exact:true}).click();
  await expect(page.getByRole("row", {name:new RegExp(id)})).toContainText("₹200.00");
  await page.getByLabel("Invoice type").selectOption("purchase");
  await page.getByLabel("Aging date").fill("2026-07-12");
  const aging = page.getByRole("region", {name:"Payable aging"});
  await expect(aging.getByRole("row", {name:new RegExp(agingSupplier)}).getByRole("cell").nth(2)).toHaveText("₹200.00");
  await expect(aging.getByText("Total outstanding", {exact:true})).toBeVisible();
  const agingAudit = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(agingAudit.violations).toEqual([]);
  for (const width of [1440, 820, 390]) {
    await page.setViewportSize({width, height:900});
    await expect(aging.getByRole("region", {name:"Counterparty table"})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.screenshot({path:testInfo.outputPath(`invoice-aging-${width}.png`), fullPage:true});
  }
  await page.setViewportSize({width:1440, height:900});

  const statement = page.getByRole("region", {name:"Reconcile a statement"});
  await statement.getByLabel("Statement file").setInputFiles({
    name: "supplier-statement.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({
      direction: "purchase", party: agingSupplier, as_of: "2026-07-12", currency: "INR",
      lines: [{invoice: id, outstanding_minor: 19900}],
    })),
  });
  await statement.getByRole("button", {name:"Compare statement"}).click();
  await expect(statement.getByRole("status")).toContainText("Review required");
  await expect(statement.getByRole("status")).toContainText("₹1.00 difference");
  await expect(statement.getByRole("row", {name:new RegExp(id)})).toContainText("Amount differs");
  for (const width of [1440, 820, 390]) {
    await page.setViewportSize({width, height:900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await statement.screenshot({path:testInfo.outputPath(`statement-review-${width}.png`)});
  }
  const statementAudit = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(statementAudit.violations).toEqual([]);
  await page.setViewportSize({width:1440, height:900});

  await signIn("paper-and-ink");
  await page.getByRole("link", {name:"Workflows", exact:true}).click();
  await page.getByRole("button", {name:"Month-end review packet"}).click();
  await page.getByLabel("Identifier").fill(id.toLowerCase());
  await page.getByRole("button", {name:"Save version"}).click();
  await expect(page.getByRole("status").filter({hasText:"Saved workflow version 1."})).toBeVisible();
  const saved = page.getByRole("region", {name:"Saved versions"}).getByRole("listitem").filter({hasText:id.toLowerCase()});
  await saved.getByRole("button", {name:"Start workflow"}).click();
  await expect(page.getByRole("status").filter({hasText:"Started Month-end review packet."})).toBeVisible();
  const run = page.getByRole("region", {name:"Execution history"}).getByRole("listitem").filter({hasText:id.toLowerCase()});
  await run.getByRole("button", {name:"Run next step"}).click();
  await expect(run).toContainText("1 checkpoint");
  const workflowAudit = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(workflowAudit.violations).toEqual([]);
  await page.screenshot({path:testInfo.outputPath("workflow-checkpoints.png"), fullPage:true});
});

test("documents the standalone setup and exposes accessible mobile navigation", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/docs");
  await expect(page.getByRole("heading", {name: "Developer guide"})).toBeVisible();
  await page.getByRole("navigation", {name: "On this page"}).getByRole("link", {name: "Agent Skills and MCP"}).click();
  await expect(page).toHaveURL(/#agent-tools$/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const audit = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(audit.violations).toEqual([]);
});

test("finds foreign invoice tools from the keyboard and previews an exact dated quote", async ({page}, testInfo) => {
  await demo(page);
  await page.keyboard.press("Control+k");
  const menu = page.getByRole("dialog", {name:"Find a workspace page"});
  await expect(menu).toBeVisible();
  await menu.getByLabel("Page name").fill("foreign");
  await menu.getByLabel("Page name").press("Enter");
  await expect(page.getByRole("heading", {name:"Foreign invoices", exact:true})).toBeVisible();
  await page.getByRole("button", {name:"Sign out"}).click();
  await expect(page.getByLabel("Workspace ID")).toBeVisible();
  await page.getByLabel("Workspace credential").fill("second-pair-of-eyes");
  await page.getByRole("button", {name:"Open workspace"}).click();
  await page.getByRole("link", {name:"Foreign invoices", exact:true}).click();
  await page.getByLabel("Rate date").fill("2026-07-22");
  await page.getByLabel("Foreign currency", {exact:true}).selectOption("USD");
  await page.getByLabel("INR per foreign unit").fill("84.005");
  await page.getByLabel("Rate source").fill("Synthetic browser rate");
  await page.getByRole("button", {name:"Save rate"}).click();
  await expect(page.getByRole("status")).toContainText("dated exchange rate");
  await page.getByLabel("Invoice date", {exact:true}).fill("2026-07-22");
  await page.getByLabel("Invoice currency").selectOption("USD");
  await page.getByLabel("Foreign invoice total").fill("123.45");
  await page.getByRole("button", {name:"Calculate INR equivalent"}).click();
  await expect(page.getByRole("status")).toContainText("₹10,370.42");
  const audit = await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]).analyze();
  expect(audit.violations).toEqual([]);
  await page.screenshot({path:testInfo.outputPath("foreign-invoice-quote.png"),fullPage:true});
});

async function tabTo(page: Page, target: ReturnType<Page["getByRole"]>, key = "Tab") {
  for (let tab = 0; tab < 24; tab++) {
    await page.keyboard.press(key);
    if (await target.evaluate(element => element === document.activeElement)) return;
  }
  await expect(target).toBeFocused();
}

async function openReportEvidence(page: Page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/workspace?demo=1#reports");
  await expect(page.getByRole("heading", { name: "Reports", exact: true })).toBeVisible();

  const skip = page.getByRole("link", { name: "Skip to content" });
  await page.keyboard.press("Tab");
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  const summary = page.getByText("Report evidence", { exact: true });
  await tabTo(page, summary);
  await page.keyboard.press("Enter");
  const contributions = page.getByRole("region", { name: "Report evidence contributions" });
  await expect(contributions).toBeVisible();
  return { summary, contributions };
}

test("traces and returns to the selected report row by keyboard at 390px", async ({ page }, testInfo) => {
  const { summary, contributions } = await openReportEvidence(page);
  const receipt = contributions.getByRole("row", { name: /^1000 2026-07-04/ })
    .getByRole("button", { name: "Trace journal", exact: true });
  await expect(receipt).toBeVisible();
  await tabTo(page, receipt);
  await page.keyboard.press("Enter");
  const evidence = page.getByRole("region", { name: "Selected journal evidence" });
  await expect(evidence.getByText("Studio Kaveri partial receipt", { exact: true })).toBeVisible();
  await expect(evidence).toBeFocused();
  await expect(evidence).toBeInViewport();
  await page.screenshot({ path: testInfo.outputPath("report-journal-390.png") });

  const back = evidence.getByRole("button", { name: "Back to report evidence" });
  await page.keyboard.press("Tab");
  await expect(back).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(receipt).toBeFocused();

  // The same journal has a second contribution. Its trigger should work independently.
  const otherContribution = contributions.getByRole("row", { name: /^1100 2026-07-04/ })
    .getByRole("button", { name: "Trace journal", exact: true });
  await tabTo(page, otherContribution);
  await page.keyboard.press("Enter");
  await expect(evidence).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(back).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(otherContribution).toBeFocused();

  await tabTo(page, summary, "Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(contributions).toHaveCount(0);
  await page.keyboard.press("Enter");
  await expect(contributions).toBeVisible();
  await expect(evidence).toHaveCount(0);
  await tabTo(page, receipt);
  await page.keyboard.press("Enter");
  await expect(evidence).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(back).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(receipt).toBeFocused();

  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const audit = await new AxeBuilder({ page }).include("#main-content").analyze();
  expect(audit.violations).toEqual([]);
});

test("clears the old journal while the next report trace is loading", async ({ page }) => {
  const { contributions } = await openReportEvidence(page);
  const receipt = contributions.getByRole("row", { name: /^1000 2026-07-04/ })
    .getByRole("button", { name: "Trace journal", exact: true });
  const supplyInvoice = contributions.getByRole("row", { name: /^2000 2026-07-02/ })
    .getByRole("button", { name: "Trace journal", exact: true });
  const evidence = page.getByRole("region", { name: "Selected journal evidence" });
  const originalJournal = evidence.getByText("Studio Kaveri partial receipt", { exact: true });

  await tabTo(page, receipt);
  await page.keyboard.press("Enter");
  await expect(originalJournal).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(receipt).toBeFocused();
  await tabTo(page, supplyInvoice);

  let releaseResponse!: () => void;
  const responseGate = new Promise<void>(resolve => { releaseResponse = resolve; });
  await page.route("**/journals/*/evidence-graph", async route => {
    await responseGate;
    await route.continue();
  }, { times: 1 });

  try {
    const request = page.waitForRequest(req => req.url().endsWith("/evidence-graph"));
    await page.keyboard.press("Enter");
    await request;
    await expect(evidence).toBeFocused();
    await expect(originalJournal).toHaveCount(0);
    await expect(evidence.getByRole("status")).toContainText("Loading accounting records");
  } finally {
    releaseResponse();
  }

  await expect(evidence.getByText("Sundial Paper supply invoice", { exact: true })).toBeVisible();
  await expect(originalJournal).toHaveCount(0);
  await expect(evidence).toBeFocused();
});
