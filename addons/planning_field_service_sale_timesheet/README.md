# Field Service Sales & Timesheets (`planning_field_service_sale_timesheet`)

Clean-room Odoo 20.0 AGPL-3 bridge adding Time & Materials billing, Product Catalog, rounded timesheets, and travel fees to Field Service interventions.

## Scope

- Links interventions to Sales Orders and Sales Order Items, with bidirectional customer synchronization and **Under Warranty** zero-price handling.
- Launches the touch-friendly **Add Products** catalog Kanban (JSON-RPC endpoints extended with `intervention_id`) and generates rounded timesheets plus fixed or distance-based **Travel Fees** on completion.
- Adds **Quotations**, **Recorded**, and **Sales Order** smart buttons, **Configuration -> Products**, company travel mode/product/timesheet project settings, and the configured travel product delete/type guard.
- Seeds the default Field Service project, technician role, service product, travel product, and material feature group.
- Extends the intervention portal and PDF report with **Time & Materials** (prices hidden when configured) and **Timesheets** sections, plus portal quotations/invoices drill-down routes.
- Batch 045 (R26–R31): material count and timesheet action without HR rights, shared auto-delivery hook and completion ordering, travel line priced by the pricelist, anglo-saxon and non-anglo-saxon invoice status for zero-priced intervention lines, portal tax labels, and warranty material/travel zero-price handling with a single rating request owned by the Field Service core.

## Batch 045 delta (R26–R31)

- **R26 — Material count and timesheet action without HR rights:** the catalog count uses elevated access for the employee timesheet product, and the timesheet smart button opens the timesheet list filtered on the intervention with the first public employee, default project, grid anchor and shift date as defaults.
- **R27 — Materials delivery and service lines on completion:** completion runs timesheets, service lines (remaining service quantity delivered), travel line and material delivery in order; material delivery uses the shared `_can_auto_deliver_material` hook (milestone service lines and, with the stock bridge installed, stock-delivered lines are not auto-delivered).
- **R28 — Travel line priced by the pricelist:** the travel line is created with product and quantity only, so the order pricelist computes its amount; a warranty intervention still zeroes it.
- **R29 — Invoice status for intervention lines:** zero-priced intervention lines are handled by Complete-side overrides on `sale.order.line` and `sale.order` (non-anglo-saxon lines become `no` with zero quantity to invoice; anglo-saxon delivered-policy lines are `no` when fully invoiced, ordered-policy lines are `invoiced` when invoiced reaches ordered and `to invoice` otherwise; fully invoiced material orders become `invoiced`). The material helper excludes employee timesheet, timesheet time and travel products.
- **R30 — Portal tax column:** billing rows join the tax `tax_label` values with a comma and space.
- **R31 — Under-warranty material lines:** completion keeps material lines at zero unit price; the single rating request on completion or after signature is handled by the planning_field_service stream.
- **Tests:** `tests/test_sale_timesheet.py` covers A23, A24, A25 and A30 scenarios.
- **Screenshots:** the UI surfaces touched by these rules (intervention form, material catalog, portal report) are baseline surfaces captured under `docs/assets/planning_field_service/`; no new screen was added by this batch and UI captures of changed states are owned by the Field Service core stream.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.5). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_timesheet
```
