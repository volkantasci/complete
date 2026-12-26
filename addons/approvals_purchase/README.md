# Approvals - Purchase (`approvals_purchase`)

Auto-installed bridge (`auto_install: True`) linking **Approvals** (`approvals`) with **Purchase** (`purchase`).

- **Dependencies:** `approvals`, `purchase`
- **License:** AGPL-3

## Capabilities

- Adds the **Create RFQ's** (`create_rfq`) flag on approval categories, automatically enforcing **Product** and **Quantity** as read-only `Required`, plus the seeded `Create RFQ's` category (`approval_category_data_rfq`, sequence prefix `APPR`).
- Filters request product lines to purchasable items, converts quantities into the supplier's unit of measure, resolves default supplier pricelists, and highlights lines missing a vendor in red (`decoration-danger`).
- Guards submission (at least one product line), approval (catalog product on every line), and RFQ creation (vendor assigned on every line), merging lines into open draft RFQs by `(company, vendor, currency)` while appending approval references to `origin`.
- Resolves each RFQ line name from the product purchase description in the vendor's language when the approval line description is untouched, keeping custom descriptions; existing draft RFQ lines are reused only when product, purchase unit of measure and line name all match.
- Exposes **Print** and **Create RFQ's** actions on approved purchase requests and the **Purchase Orders** smart button once linked, posts purchase order state transitions back into the approval request chatter, and decrements/removes linked draft RFQ lines (or schedules a warning activity on confirmed purchase orders) upon approval cancellation.

## Screenshots

![Approval category with Create RFQ's enabled](../../docs/assets/approvals_purchase/01-approvals-purchase-category.png)

![Approved purchase approval request ready to create RFQs](../../docs/assets/approvals_purchase/02-approvals-purchase-request-approved.png)

![Purchase approval request linked to generated Purchase Orders](../../docs/assets/approvals_purchase/03-approvals-purchase-request-rfq-linked.png)

![Approved purchase approval request in dark mode](../../docs/assets/approvals_purchase/21-approvals-purchase-request.dark.png)

![Approved purchase approval request on mobile touch viewport](../../docs/assets/approvals_purchase/24-approvals-purchase-request.mobile.png)
