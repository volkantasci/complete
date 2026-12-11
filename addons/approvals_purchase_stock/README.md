# Approvals - Purchase - Stock (`approvals_purchase_stock`)

Auto-installed bridge (`auto_install: True`) linking **Approvals - Purchase** (`approvals_purchase`) with **Purchase Stock** (`purchase_stock`).

- **Dependencies:** `approvals_purchase`, `purchase_stock`
- **License:** AGPL-3

## Capabilities

- Adds a company-scoped **Warehouse** (`warehouse_id`) selector per approval product line (visible to multi-warehouse users when location selection is active on RFQ categories).
- Extends RFQ consolidation domains and header values with the warehouse's incoming receipt operation type (`picking_type_id`), splitting draft RFQs automatically per `(company, vendor, currency, picking_type_id)`.
- Automatically hides the header **Location** field on RFQ approval requests when multi-warehouse routing is active (`hide_location`).

## Screenshots

![Draft RFQ routed to the selected destination warehouse receipt operation type](../../docs/assets/approvals_purchase_stock/04-approvals-purchase-stock-rfq.png)
