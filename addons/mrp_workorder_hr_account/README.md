# Employees Cost Registration on Production (`mrp_workorder_hr_account`)

Clean-room AGPL-3.0-only Work Order Employee Labor Costing bridge connecting Shop Floor Work Orders to Production Analysis for Complete on Odoo 20.0 Community.

## Features
- Posts `[EMPL]` employee-tagged analytic entries on work-order productivity updates and removes them on cancellation.
- Adds **Total Employee Cost**, **Employee Cost / Unit**, **Total Operation Cost**, **Operation Cost / Unit**, and expected unit cost benchmarks to Production Analysis.
- Work-center cost aggregates the work order's stored duration (expected duration in estimated mode), while employee cost sums the productivity intervals (expected duration times the work order employee hourly cost in estimated mode).
- Expected operation cost uses the product-specific capacity, else the generic capacity, else a non-zero capacity, else the BoM quantity (1 when zero) as the cycle base, avoiding division by zero.
