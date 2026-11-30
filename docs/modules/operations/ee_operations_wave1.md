# Operations & Field Suite Wave 1 (Barcode, Shop Floor, Worksheets, Data Cleaning)

This document covers the four original AGPL-3.0-only applications delivered in Sprint 3 to
close the Operations & Field Enterprise gap on Odoo 20 Community:

1. **`stock_barcode`** (Apps Store: **Barcode**, replaces CE `base.module_stock_barcode` stub):
   - Full-screen Owl 3 warehouse scanner (`complete_stock_barcode_app`, route `/odoo/barcode`)
     supporting HID keyboard barcode scanners and touch controls.
   - Smart multi-entity scanner (`stock.picking.complete_barcode_scan`) handling command
     barcodes (`O-CMD.VALIDATE`, `O-CMD.PACK`), location barcodes (`stock.location`), packages
     (`stock.package`), products (main `barcode`, `product_multi_barcode` `product.barcode`, or
     `default_code`), and lots/serials (`stock.lot`).
   - Integrated Inventory Count mode (`stock.quant.complete_barcode_inventory_scan` /
     `complete_barcode_inventory_apply`) and immutable scan audit log (`complete.barcode.scan.log`).
2. **`mrp_workorder`** (Apps Store: **MRP II**, replaces CE `base.module_mrp_workorder` stub):
   - Full-screen Owl 3 **Shop Floor** tablet console (`complete_mrp_shop_floor_app`, route
     `/odoo/shop-floor`) with workcenter tabs, live work order Start/Pause/Done controls,
     component visibility, and 1-tap scrap recording (`stock.scrap`).
   - BOM operation step templates (`complete.operation.step.template`) automatically copied onto
     every work order (`complete.workorder.step`) with instructions, pass/fail checks, numeric
     tolerance validation (`norm_min`..`norm_max`), and quality-gated completion.
3. **`complete_worksheet`** (Apps Store: **Worksheets**):
   - Reusable custom worksheet templates (`complete.worksheet.template` + questions), filled
     worksheet entries (`complete.worksheet.entry`), required-question enforcement, customer
     signatures, QWeb PDF report (`report_worksheet_entry_doc`), and direct bridges onto
     `fsm.order`, `maintenance.request`, and `qc.inspection`.
4. **`complete_data_recycle`** (Apps Store: **Data Cleaning & Recycle**):
   - Field normalization (`trim`, `title_case`, `upper`, `lower`, `phone_clean`) and duplicate
     detection/archiving (`complete.cleaning.rule` / `complete.cleaning.record`).
   - Age- and domain-based retention rules (`complete.recycle.rule` / `complete.recycle.record`)
     supporting both manual review queues and automatic daily cron execution (`ir.cron`).

Back to the [roadmap](../../roadmap.md).
