# Phase 6 — Operations Suite

Complete's Operations phase combines 33 ported OCA 20.0 modules (`oca/`) with 3 original AGPL-3.0-only apps (`addons/`) built on Complete's Phase 1 `web_gantt` and Phase 2 `complete_ai_gateway`.

## OCA 20.0 Operations Modules (`oca/`)

- **Manufacturing, MRP/MPS & Quality (`OCA/manufacture`, 12 modules):**
  - Native 20.0 (6): `mrp_multi_level`, `mrp_warehouse_calendar`, `mrp_production_unique_lot`, `mrp_subcontracting_purchase_link`, `mrp_subcontracting_resupply_status`, `mrp_workorder_last_worker` — multi-level MRP netting & planned orders, warehouse-calendar scheduling, unique MO lots, subcontracting purchase/resupply tracking, and work order operator tracking.
  - Ported 19.0 → 20.0 (6): `quality_control_oca`, `quality_control_stock_oca`, `mrp_multi_level_estimate`, `mrp_bom_hierarchy`, `mrp_bom_tracking`, `mrp_tag` — quality tests & stock picking inspections, demand-estimate MPS integration, visual BoM hierarchy, BoM chatter audit trail, and MO tagging.
- **Maintenance (`OCA/maintenance`, 9 modules):**
  - Native 20.0 (3): `maintenance_equipment_ref`, `maintenance_partner`, `maintenance_purchase`.
  - Ported 19.0 → 20.0 (6): `base_maintenance`, `maintenance_plan`, `maintenance_equipment_hierarchy`, `maintenance_equipment_status`, `maintenance_project`, `maintenance_timesheet` — preventive maintenance plans & scheduled request generation, equipment parent/child hierarchy & status, project linkage, and maintenance timesheets.
- **Warehouse, Inventory & Barcode (`OCA/stock-logistics-*`, 12 modules):**
  - Native 20.0 (6): `stock_warehouse_calendar`, `stock_demand_estimate`, `stock_warehouse_out_pull`, `stock_picking_invoice_link`, `stock_picking_sale_order_link`, `stock_restrict_lot`.
  - Ported 19.0 → 20.0 (6): `product_multi_barcode`, `stock_inventory`, `stock_move_location`, `stock_picking_type_user_restriction`, `stock_no_negative`, `stock_picking_back2draft` — multi-barcode products, inventory adjustment sessions, bin-to-bin transfer wizard, operation-type access restrictions, negative-stock prevention, and picking reset to draft.

## Original Complete Operations Apps (`addons/`)

- **`complete_mrp_gantt`**: Interactive `web_gantt` timeline views for Manufacturing Orders (`mrp.production`) and Work Orders (`mrp.workorder`) grouped by work center, with dependency arrows (`blocked_by_workorder_ids` / `needed_by_workorder_ids`), work center overlap counts, predecessor alignment, and cascading schedule shifts.
- **`complete_plm`**: Standalone AGPL-3.0-only Product Lifecycle Management (PLM) app (`complete.plm.change`, `complete.plm.stage`, `complete.plm.bom.delta`) with customizable approval stages, staging BoM revision cloning (`revision_number`), automated component diff tables, chatter audit trails, and one-click revision promotion.
- **`complete_operations_ai`**: Bridges `complete_ai_gateway` into Maintenance (`maintenance.request` AI fault diagnostics with equipment failure history), Quality Control (`qc.inspection` ISO 9001 AI CAPA & root-cause analysis), and Manufacturing (`mrp.production` interactive AI Assistant).
