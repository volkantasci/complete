# Accounting - MRP (`mrp_account_enterprise`)

Clean-room AGPL-3.0-only Manufacturing Cost Analysis & Work Center Analytic Distribution addon for Complete on Odoo 20.0 Community.

## Features
- Virtual **Production Analysis** (`mrp.report`) SQL reporting across Graph, Pivot, List, and Detail Form views with quantity-weighted unit cost averages, by-product cost share adjustments, and yield percentage.
- Operation duration and work-center cost use the work order's stored duration (its expected duration in estimated cost mode when non-zero), not the sum of productivity intervals; the hourly rate prefers the work order's own rate and falls back to the work center rate through the work order's work center.
- **Analytic Distribution** on Work Center form and list views.
- Clean-room Manufacturing Cost Structure report styles.

## Screenshots

- [Production Analysis Pivot](../../docs/assets/mrp_account_enterprise/production_analysis_pivot.png)
