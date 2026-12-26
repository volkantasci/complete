Shop Floor (`mrp_workorder`)
============================

AGPL-3.0-only Manufacturing Shop Floor application for Odoo 20 Community, built under
Track A-UX (`004-mrp-shop-floor`) for full visual and workflow parity across desktop,
tablet landscape, mobile, and dark theme.

Capabilities
------------
- Fullscreen Shop Floor workspace (`/odoo/shop-floor`) with first-load workcenter
  onboarding, Overview (All MO), My WO, color-coded workcenter tabs (with blocked
  danger status and automatic overflow `+` dropdown), search bar with MO/WO filter
  facets and favorites, pagination, and scoped PWA installation.
- Server-session operator sidebar & mobile drawer with PIN keypad validation,
  Select Operators dialog, live per-workcenter elapsed minutes, and workcenter
  Allowed Employees access enforcement.
- Doubly-linked operation instruction steps (`quality.point` / `quality.check`):
  Register Production (with lot/serial generation), Take a Picture, Register Consumed
  Materials (with Stock Quant picker and indented tree sub-rows), Instructions
  (fullscreen HTML + embedded PDF viewer), Register By-products, Print Product Label,
  and Print Lot/SN Label.
- Card Options (`⋮`) touch grid: Register Quantity / Lot, Scrap, Modify Routing
  (Move to Work Center / Add Work Order), Add Component, Add By-product, Open
  Manufacturing Order, Update Instructions (feedback loop to BOM chatter), Update
  Employee Time Spent, and Workcenter Block / Unblock.
- Hardware barcode scanner bus dispatch (`PAUS`, `NEXT`, `PRPL`, `CLWO`, `CLMO`,
  MO/WO/Employee/Workcenter/Product/Lot scans) and dynamic Code128 PDF reference sheets.

Wave R1 (046) deltas
--------------------
- **Gantt undo/rollback exact dates:** `mrp.workorder._web_gantt_get_undo_vals` drops only
  the planned-date payloads that differ from the stored value by one second or less; any
  non-date key is kept, and when nothing differs the original value set is written back.
  `gantt_undo_drag_drop` and `action_rollback_scheduling` apply the helper per work order
  (string or integer keys).
- **Copied work-order check joins the chain:** `quality.check.copy` inserts the copy right
  after the original whenever the original belongs to a work order or has a chain neighbour;
  deleting the copy repairs the chain as before.
- **Next sequence for new operation steps:** `quality.point.default_get` (with the operation
  context) assigns the highest sequence of the operation plus 10, or 10 when the operation
  has no step yet.
- **Overview Produce footer:** the **Produce** footer button is shown only on manufacturing
  order cards without work orders and with an auto-closing operation type; work-order cards
  keep the baseline Produce / Mark as Done rules.
- **Menu closes before its action:** the Shop Floor menu closes before a backend action
  opens and reloads its state when the action closes.
- **Quality step dialogs keep their record context:** the component exposes the step's check
  record (`stepCheckRecord`, `moveCheckRecord`, `getStepCheckRecord`) and passes it to the
  custom step/move hooks; rows without a check do not open a check dialog.
- **Search dropdown anchoring:** the dropdown is anchored under its search toggle on desktop,
  stacks vertically full-width on small screens, and the WO Filters container takes the full
  row on the 390px viewport.
- **Demo-sheet link visibility:** the **Print Shop Floor demo sheet** link in Manufacturing
  Settings follows the computed `show_shopfloor_demo_sheet` flag (work orders enabled and
  demo data present).
- **Publisher activity filter:** the publisher warranty activity filters include the
  work-order assigned-employees relation.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/mrp_workorder/`:

![Shop Floor (Dark)](../../docs/assets/mrp_workorder/01-shop-floor-dark.png)

![Shop Floor (Mobile)](../../docs/assets/mrp_workorder/01-shop-floor.mobile.png)

![Shop Floor](../../docs/assets/mrp_workorder/01-shop-floor.png)

![Work Centers Overview](../../docs/assets/mrp_workorder/02-work-centers-overview.png)

![Shop Floor Overview with Produce only on the no-work-order card](../../docs/assets/mrp_workorder/03-shop-floor-overview-produce.png)

![Shop Floor Overview (Mobile)](../../docs/assets/mrp_workorder/03-shop-floor-overview-produce.mobile.png)

![Shop Floor Search Menu](../../docs/assets/mrp_workorder/04-shop-floor-search-menu.png)

![Shop Floor Search Menu (Mobile)](../../docs/assets/mrp_workorder/04-shop-floor-search-menu.mobile.png)

![Shop Floor Search Menu (Dark)](../../docs/assets/mrp_workorder/04-shop-floor-search-menu-dark.png)

![Manufacturing Settings demo-sheet link](../../docs/assets/mrp_workorder/05-manufacturing-settings-demo-sheet.png)
