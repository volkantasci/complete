# Field Service Barcodes (`planning_field_service_sale_timesheet_barcodes`)

Clean-room Odoo 20.0 AGPL-3 bridge adding hardware and camera barcode scanning inside the Field Service Product Catalog Kanban.

## Scope

- Adds `action_fsm_add_product_from_barcode(barcode)` on `planning.slot`: matches products by barcode, falls back to packaging (`product.uom`) barcodes and converts the added quantity to the base unit, returns a warning for unknown or non-editable items, opens the serial tracking wizard for tracked products, or increments the catalog quantity and returns updated quantity/subtotal.
- Patches the Field Service catalog Kanban controller with a **Scan** button, listens to the Community barcode service `barcode_scanned` bus event under a mutex, and opens the manual barcode scanner dialog.
- Batch 045 (R32): adds unit and browser test coverage for the field-service catalog barcode behavior (product and packaging barcodes, unmatched barcode warning, locked-order rejection, section-aware quantity increments, tracked-product wizard). To hold the covered behavior the scan action also accepts an optional section id, warns and changes nothing on a locked order, and keeps sections isolated (a scan inside a section touches only that section's line; a scan outside sections creates or increments the outside line).

## Batch 045 delta (R32)

- **Tests:** `tests/test_barcodes.py` covers A9 baseline scanning plus A26 product/packaging, unmatched barcode, locked order, section-aware scan and tracked-product wizard scenarios; `static/tests/barcode_scan.test.js` is a hoot unit test registered in the `web.assets_unit_tests` bundle through the manifest and exercises the catalog controller's scan handling (matched quantity update, warning notification, tracking wizard action, non-FSM catalog ignore).
- **Behavior guards needed by A26:** scanning on a locked order returns a warning and changes nothing; an optional `section_id` scopes the quantity update to the lines of that section, and without a section only lines outside any section are created or incremented.
- **Screenshots:** R32 is test-coverage driven and adds no new UI surface; the catalog surface is documented in the baseline captures under `docs/assets/planning_field_service/`.

## Provenance

Spec package: `032-wave-d4-field-service` (`model.md` 3.8). See [docs/module-authoring.md](../../docs/module-authoring.md).

## Tests

```
make test MODULES=planning_field_service_sale_timesheet_barcodes
```
