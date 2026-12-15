# Field Service Barcodes (`planning_field_service_sale_timesheet_barcodes`)

Clean-room Odoo 20.0 AGPL-3 bridge adding hardware and camera barcode scanning inside the Field Service Product Catalog Kanban.

## Scope

- Adds `action_fsm_add_product_from_barcode(barcode)` on `planning.slot`: matches products by barcode, falls back to packaging (`product.uom`) barcodes and converts the added quantity to the base unit, returns a warning for unknown or non-editable items, opens the serial tracking wizard for tracked products, or increments the catalog quantity and returns updated quantity/subtotal.
- Patches the Field Service catalog Kanban controller with a **Scan** button, listens to the Community barcode service `barcode_scanned` bus event under a mutex, and opens the manual barcode scanner dialog.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.8). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_timesheet_barcodes
```
