# Complete MRP Accountant

Original Complete settings bridge for manufacturing WIP accounting and stock valuation
(not an Enterprise parity module). It exposes CE company fields for the Manufacturing WIP
account without changing any model, and adds the Inventory Valuation settings shortcut.

## What it adds

- **Manufacturing > Settings > WIP Accounting**: the CE company fields
  `account_production_wip_account_id` and `account_production_wip_overhead_account_id`
  exposed as company-dependent settings, plus a **Post WIP Accounting Entry** button/menu
  that opens the existing CE `mrp.account.wip.accounting` wizard
  (`mrp_account.action_wip_accounting`). Invoicing > Accounting > Closing also gets the
  **Post WIP Accounting Entry** menu item for month-end manual WIP posting.
- **Invoicing > Settings > Inventory Valuation**: **Valued Locations** opens
  `stock.location` filtered to Production and Inventory Loss locations (the CE usages
  that carry a valuation account), and **Product Categories** opens the CE product
  categories where Valuation, Cost Method and Stock Valuation Account are configured.
- No duplicate EE company-level valuation fields; CE's per-category valuation model is
  kept as-is.

## Dependencies

`mrp_account`, `stock_account`, `account` (CE 20.0). No model is created or changed;
all persistence is on existing `res.company` fields.

## Usage

1. Invoicing > Configuration > Settings > Inventory Valuation: click **Valued Locations**
   to review Production / Inventory Loss locations and their valuation accounts, or
   **Product Categories** for the CE per-category valuation settings.
2. Manufacturing > Configuration > Settings > WIP Accounting: set the Production WIP
   Account and Production WIP Overhead Account per company and click **Post WIP
   Accounting Entry** (or Invoicing > Accounting > Closing > Post WIP Accounting Entry)
   to post/reverse a WIP entry.

## Design and tests

- Design document: [docs/modules/accounting/mrp_accountant.md](../../docs/modules/accounting/mrp_accountant.md)
- Tests: `make test MODULES=complete_mrp_accountant,mrp_account,mrp_account_enterprise,stock_account`
- Provenance: [provenance/complete_mrp_accountant.yaml](../../provenance/complete_mrp_accountant.yaml)
