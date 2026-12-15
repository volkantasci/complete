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
2. **`mrp_workorder`** (Apps Store: **Shop Floor**, replaces CE `base.module_mrp_workorder` stub; **Track A-UX verified 15/15 side-by-side** in slice `004-mrp-shop-floor`):
   - Full-screen Owl 3 **Shop Floor** workspace (`mrp_display`, route `/odoo/shop-floor`)
     with first-load workcenter onboarding illustration, Overview (All MO), My WO,
     color-coded workcenter tabs (with blocked danger indicator and automatic overflow
     `+` dropdown), search bar with MO/WO filters & favorites, pagination, responsive
     tablet/mobile modes, and dark theme (`shop_floor.dark.scss`).
   - Server-session operator sidebar & mobile drawer with PIN keypad validation,
     Select Operators dialog, active workcenter pills with live ticking elapsed timers,
     workcenter Allowed Employees access enforcement, and employee hourly labor costing.
   - Doubly-linked BOM operation instruction steps (`quality.point` / `quality.check`):
     Register Production (with lot/serial generation), Take a Picture, Register Consumed
     Materials (with Stock Quant picker and indented tree move-line rows), Instructions
     (fullscreen HTML + embedded PDF viewer), Register By-products, Print Product Label,
     Print Lot/SN Label, Card Options (`⋮`) touch grid (Scrap, Modify Routing, Add
     Component/By-product, Update Instructions feedback loop to BOM chatter, Update
     Time Spent, Block/Unblock), hardware barcode scanner bus dispatch (`PAUS`, `NEXT`,
     `PRPL`, `CLWO`, `CLMO`), and dynamic Code128 PDF sheets.
3. **`complete_worksheet`** (Apps Store: **Worksheets** — retired in Wave D4 `032-wave-d4-field-service`, superseded by canonical `worksheet` and the Field Service worksheet bridges):
   - Reusable custom worksheet templates (`complete.worksheet.template` + questions), filled
     worksheet entries (`complete.worksheet.entry`), required-question enforcement, customer
     signatures, QWeb PDF report (`report_worksheet_entry_doc`), and direct bridges onto
     `fsm.order`, `maintenance.request`, and `quality.check`.
4. **`complete_data_recycle`** (Apps Store: **Data Cleaning & Recycle**):
   - Field normalization (`trim`, `title_case`, `upper`, `lower`, `phone_clean`) and duplicate
     detection/archiving (`complete.cleaning.rule` / `complete.cleaning.record`).
   - Age- and domain-based retention rules (`complete.recycle.rule` / `complete.recycle.record`)
     supporting both manual review queues and automatic daily cron execution (`ir.cron`).

Back to the [roadmap](../../roadmap.md).
