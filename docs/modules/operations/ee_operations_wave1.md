# Operations & Field Suite Wave 1 (Barcode, Shop Floor, Worksheets, Data Cleaning)

This document covers the four original AGPL-3.0-only applications delivered in Sprint 3 to
close the Operations & Field Enterprise gap on Odoo 20 Community:

1. **`stock_barcode`** (Apps Store: **Barcode**, replaces CE `base.module_stock_barcode` stub; **Track A-UX verified 20/20 side-by-side** in slice `003-stock-barcode`):
   - Full-screen Owl 3 **Barcode Home Dashboard** (`/odoo/barcode`), **Operations Overview**
     colored operation-type kanban, and **Picking List** scan-to-filter kanban.
   - **Active Transfer & Physical Inventory Scanner** (`stock_barcode_client_action`) with sticky
     location grouping, mandatory source/product scan rules (`Barcode App` tab with live
     **Instructions Preview**), monospace quantity counters, state washes (light & dark mode),
     **Line Edit Form & Digipad** with **Quantity in Stock** picker, **Actions & Print** sheet,
     **Scrap**, **Cancel Transfer** wizard, **Incomplete Transfer** backorder modal, **Confirm
     Inventory Adjustment** modal, operational command barcodes (`OCDMENU`, `OBTVALI`, `OBTPACK`,
     `OCDCANC`, `OBTSCRA`, `OBTRETU`, `OBTPRSL`, `OBTPROP`, `OBTAPPLY`, `OBTWREV`, `OBTUPCK`),
     dynamic ReportLab Code128 PDF sheets, and `complete.barcode.scan.log` audit trail.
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
