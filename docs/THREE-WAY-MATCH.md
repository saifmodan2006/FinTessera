# Three-way purchase matching

Compare one purchase order with the goods receipts and supplier invoices that cite it. Supply normalized line references, item IDs, quantities in a consistent whole base unit, and net amounts in integer INR paise. Use one normalized row for each source document and purchase-order line. Multiple receipt or invoice documents can reference the same line. Use the vendor's net value before tax and freight for each invoice line.

The development API accepts the document at `POST /procurement/three-way-match` with a workspace reader credential. The read-only stdio tool `compare_purchase_documents` accepts the same object under `documents`. [Synthetic example](https://github.com/saifmodan2006/FinTessera/blob/main/examples/three-way-purchase.json)

The report retains document references, compares ordered, received and invoiced quantities, and checks invoice unit price and line arithmetic. The invoice variance is the stated invoice net minus the PO unit price multiplied by the invoiced quantity. Records with an unrecognized order line, supplier or item go to review. A partial receipt results in a quantity exception. Matching produces a comparison for review without posting or approving an entry. The preview accepts normalized data supplied by the caller.
