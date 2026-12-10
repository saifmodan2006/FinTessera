# Inventory and cost of goods sold

Set up a company product with a quantity unit and precision, an unused stock account code in the 1300–1499 range, and expense codes for cost of goods sold and inventory differences. Add the warehouses that physically hold stock. The **Inventory** workspace displays posted warehouse quantity alongside company-level weighted-average value and the directly observed ledger balance.

Opening stock and purchases add confirmed cost in INR paise. An issue recognizes cost of goods sold at the moving weighted average. A transfer changes warehouse quantities with an audit entry and preserves company quantity and value. Monetary stock adjustments go through the same independent approval workflow as issues and purchases. Record the sales invoice through the invoice workflow. The stock issue records the COGS side.

Quantity inputs are integer smallest stock units. For a product configured with three decimal places, 1,250 smallest units represent 1.250 units. Monetary allocation uses exact rational arithmetic with half-even paise rounding. The final issue consumes all remaining value. An entry that rounds to zero paise requires a larger grouped quantity in this preview. Negative quantities and adjustments dated before the latest recorded movement are rejected.

Sales returns restore the original issue's cost using cumulative proportional allocation. Purchase returns remove current weighted-average stock value and settle the portion of the vendor refund allocated to the original purchase. The difference posts to the configured inventory variance account. Each return requires the original journal and warehouse. A reversal restores the exact original quantity and amount, after later effective movements have been unwound. Review these return policies and the selected offset accounts with your accountant.

The independent synthetic example receives 10 units at ₹100 each and 10 at ₹140 each, then issues five at the ₹120 moving average. The verified issue records ₹600 COGS and leaves 15 units valued at ₹1,800.

```sh
fintessera inventory-valuation --through 2026-04-03 --sku item1
```

The reader API is `GET /inventory?through=YYYY-MM-DD&sku=SKU`. The optional SKU limits the result to one product. MCP exposes `get_inventory_valuation`. Movement evidence links to its posted journal and retains original return and reversal relationships. FIFO, serial and lot tracking, and per-warehouse separate cost pools remain open.
