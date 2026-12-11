# Stock Barcode Fleet (`stock_barcode_fleet`)

Auto-installed bridge (`auto_install: True`) linking **Barcode** (`stock_barcode`) with **Stock Transport** (`stock_fleet`).

- **Dependencies:** `stock_barcode`, `stock_fleet`
- **License:** AGPL-3

## Capabilities

- Exposes `stock.picking.action_print_cmr()` and `stock.picking.batch.action_print_cmr_batch()` returning the Fleet CMR (`stock_fleet.action_report_cmr`) and consolidated Batch CMR (`stock_fleet.action_report_cmr_batch`) PDF report actions with configuration prompts disabled and auto-close on download.
- Appends the **Print CMR** button (`o_print_cmr` / `o_print_cmr_batch`) inside the Barcode Actions & Print sheet strictly for outgoing deliveries and outgoing batch transfers (`picking_type_code == "outgoing"`), omitting it on incoming receipts and internal transfers.

## Screenshots

![Outgoing delivery Actions & Print sheet with Print CMR button](../../docs/assets/stock_barcode_fleet/12-barcode-fleet-actions-cmr.png)

![Outgoing batch transfer Actions & Print sheet with consolidated Print CMR button](../../docs/assets/stock_barcode_fleet/13-barcode-fleet-batch-cmr.png)
