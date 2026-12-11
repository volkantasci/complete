# Barcode Quality MRP module (`stock_barcode_quality_mrp`)

Auto-installed bridge (`auto_install: True`) linking **MRP Barcode** (`stock_barcode_mrp`) with **Manufacturing Quality** (`quality_mrp`).

- **Dependencies:** `stock_barcode_mrp`, `quality_mrp`
- **License:** AGPL-3

## Capabilities

- Isolates Manufacturing Order–level quality checks from work-order inspection steps when Shop Floor (`mrp_workorder`), Work Order Quality (`quality_mrp_workorder`), and Work Order Worksheet (`quality_mrp_workorder_worksheet`) are co-installed.
- Replaces the **Produce** footer CTA with the prominent green uppercase **QUALITY CHECKS** button while MO-level checks remain pending, keeping **Register By-Product** positioned after it and restoring **Produce** immediately once required checks pass.
- Supports launching both pending MO quality check wizards and on-demand quality checks from the Barcode MO Actions sheet, and cleans up unfinished checks when an MO is cancelled from Barcode.

## Screenshots

![Barcode Manufacturing Order with pending quality checks hiding Produce behind green QUALITY CHECKS CTA](../../docs/assets/stock_barcode_quality_mrp/17-barcode-quality-mo-pending.png)

![Barcode Manufacturing Order Pass/Fail Quality Check wizard modal](../../docs/assets/stock_barcode_quality_mrp/18-barcode-quality-mo-wizard.png)

![Barcode Manufacturing Order with pending quality checks in dark mode](../../docs/assets/stock_barcode_quality_mrp/19-barcode-mo-quality.dark.png)
