# Field Service Sales & Timesheets (`planning_field_service_sale_timesheet`)

Clean-room Odoo 20.0 AGPL-3 bridge adding Time & Materials billing, Product Catalog, rounded timesheets, and travel fees to Field Service interventions.

## Scope

- Links interventions to Sales Orders and Sales Order Items, with bidirectional customer synchronization and **Under Warranty** zero-price handling.
- Launches the touch-friendly **Add Products** catalog Kanban (JSON-RPC endpoints extended with `intervention_id`) and generates rounded timesheets plus fixed or distance-based **Travel Fees** on completion.
- Adds **Quotations**, **Recorded**, and **Sales Order** smart buttons, **Configuration -> Products**, company travel mode/product/timesheet project settings, and the configured travel product delete/type guard.
- Seeds the default Field Service project, technician role, service product, travel product, and material feature group.
- Extends the intervention portal and PDF report with **Time & Materials** (prices hidden when configured) and **Timesheets** sections, plus portal quotations/invoices drill-down routes.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.5). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_timesheet
```
