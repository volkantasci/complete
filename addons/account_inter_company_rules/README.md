# Inter-Company Invoice & Bill Rules (`account_inter_company_rules`)

Clean-room automated multi-company customer invoice and credit note mirroring engine for Complete Accounting.

- **Dependencies:** `account`
- **Auto-Install:** No (`application: False`)
- **License:** AGPL-3

## Capabilities

- Configures per-company **Inter-Company Transactions** in General Settings (**Create Vendor Bills**, target **Purchase Journal**, and **Create as** `Draft` or `Validated`).
- Automatically mirrors posted Customer Invoices (`out_invoice`) and Credit Notes (`out_refund`) addressed to a sister company's partner into Vendor Bills (`in_invoice`) and Vendor Credit Notes (`in_refund`) in the target company with loop protection (`auto_generated`, `auto_invoice_id`).
- Preserves exact source unit prices while recomputing destination purchase taxes via validated fiscal positions, mirrors payment reference, invoice origin, and shared payment terms, strips seller-private products and analytic accounts while merging destination default Analytic Distribution Models with shared analytic accounts, and automatically mirrors generated Send & Print PDF attachments onto the destination bill.

## Screenshots

![General Settings Inter-Company Transactions](../../docs/assets/account_inter_company_rules/12-interco-general-settings.png)

![Source Posted Inter-Company Customer Invoice](../../docs/assets/account_inter_company_rules/13-interco-source-invoice.png)

![Mirrored Auto-Generated Vendor Bill with Payment Reference and PDF](../../docs/assets/account_inter_company_rules/14-interco-mirrored-bill.png)
