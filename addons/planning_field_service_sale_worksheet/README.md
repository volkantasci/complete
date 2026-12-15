# Field Service Sale Worksheets (`planning_field_service_sale_worksheet`)

Clean-room Odoo 20.0 AGPL-3 bridge propagating default worksheet templates from plannable service products to auto-generated interventions.

## Scope

- Adds a company-dependent `worksheet_template_id` on `product.template` shown on the Sales product form when **Plan Services** is enabled and cleared when disabled.
- Propagates the product's worksheet template onto auto-generated shifts through `sale.order.line._planning_slot_values()` and intervention defaults.
- Unions worksheet-backed and sales/timesheet-backed report availability domains.
- Links the seeded Field Service product to an existing shift worksheet template when present at installation.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.7). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_worksheet
```
