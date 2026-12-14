# Vendor Bill: Release to Pay (`account_3way_match`)

Clean-room three-way matching engine comparing Purchase Orders, Receipts, and Vendor Bills in Complete Accounting and Purchase.

- **Dependencies:** `purchase`
- **Auto-Install:** No (`application: False`)
- **License:** AGPL-3

## Capabilities

- Computes line-level `can_be_paid` and bill-level `release_to_pay` (`Yes`, `No`, `Exception`) across both **On received quantities** and **On ordered quantities** purchase control policies, using currency-converted unit price comparisons and `Product Unit` decimal precision.
- Supports manual **Should Be Paid** overrides with automatic **Force Status** toggling (while keeping paid moves, non-bill moves, and empty bills cleanly at `No`).
- Extends Vendor Bill search filters (**Bills to Validate**, **Bills to Pay**, **Bills in Exception**) without affecting Customer Invoices, and integrates natively with Odoo 20's `SQL` / `Query` Purchase Journal dashboard metrics.

## Screenshots

![Purchase Settings 3-way matching toggle](../../docs/assets/account_3way_match/08-3way-purchase-settings.png)

![Vendor Bill Other Info showing Should Be Paid Yes](../../docs/assets/account_3way_match/09-3way-bill-yes.png)

![Vendor Bill Other Info with inline Force Status override](../../docs/assets/account_3way_match/10-3way-bill-forced-override.png)

![Vendor Bills search dropdown filters](../../docs/assets/account_3way_match/11-3way-bills-list-filters.png)

![Vendor Bill Other Info on Mobile](../../docs/assets/account_3way_match/29-mobile-3way-bill.png)
