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

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/mrp_workorder/`:

![Shop Floor (Dark)](../../docs/assets/mrp_workorder/01-shop-floor-dark.png)

![Shop Floor (Mobile)](../../docs/assets/mrp_workorder/01-shop-floor.mobile.png)

![Shop Floor](../../docs/assets/mrp_workorder/01-shop-floor.png)

![Work Centers Overview](../../docs/assets/mrp_workorder/02-work-centers-overview.png)
