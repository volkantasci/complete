# MRP Barcode (`stock_barcode_mrp`)

Auto-installed bridge (`auto_install: True`) linking **Barcode** (`stock_barcode`) with **Manufacturing** (`mrp`).

- **Dependencies:** `stock_barcode`, `mrp`
- **License:** AGPL-3

## Capabilities

- Adds **Manufacturing** (`mrp_operation`) operation cards displaying ready MO counts (`count_mo_confirmed`) inside Barcode Operations, launching the fullscreen mobile Manufacturing Orders kanban (`mrp_action_kanban`) with **To Do** and **MO Ready** default filters and order/product barcode scan filtering (`filter_on_barcode`).
- Enables fullscreen Manufacturing Order execution (`stock_barcode_mo_client_action`) with the **Producing** finished-product header card (`HeaderComponent`), `+` lot/serial generation (`set_lot_producing`), joined header edit form launching the Change Production Quantity wizard (`change_production_qty` widget), proportional scaling (`barcode_update_qty_producing`), mandatory component/tracking scan bypasses and consumption-warning guards, dedicated **Register By-Product** mode with tracked by-product `+` lot generation, partial packing (`action_put_in_pack`), backorder completion, and phantom kit explosion grouped by BoM line.
- Dispatches Manufacturing Order and barcoded `mrp_operation` scanning from the Barcode main menu, handles atomic persistence at `/stock_barcode_mrp/save_barcode_data`, prints the RBAC-gated Manufacturing command & operation-type barcode PDF sheet (`barcode_mrp_commands_and_operation_types`, restricted to `mrp.group_mrp_user`, HTTP 404 otherwise), grants `stock_barcode.group_barcode_user` read access to `mrp.production`, `mrp.bom`, and `mrp.bom.line`, and restores the baseline Barcode Operations domain on uninstall (`restore_barcode_operation_types`).
- **Deduplicated header package labels (R42):** the finished-line package labels beside the barcode MO header are a set — each distinct destination package name and the **No Package** label appear once, in first-seen order, when at least one finished line has a destination package; the list is empty when no finished line is packed.
- **Scrap source location of a done order (R43):** opening the scrap form in a barcode MO session pre-fills the order's destination location for a done order (working location otherwise); scrapping the finished product of a done order records the scrap from its destination location with quantity 1 in done state. The Scrap action stays available for non-draft orders.
- **Backorder with automatic label printing (R44):** in a barcode session (`barcode_view` context) the backorder wizard keeps the base multi-print action (`do_multi_print`) and adds a closing alternate action so the labels print and the client returns to the barcode screen with no backend redirect; any other base result becomes the plain return-to-barcode result. Non-barcode calls keep the base backorder result unchanged.

## Screenshots

![Barcode Operations screen showing Manufacturing operation card and ready counter](../../docs/assets/stock_barcode_mrp/01-barcode-operations-mrp.png)

![Barcode Manufacturing Orders kanban with To Do and MO Ready filters](../../docs/assets/stock_barcode_mrp/02-barcode-mo-kanban.png)

![Barcode Manufacturing Order main screen with Producing card and completed component lines](../../docs/assets/stock_barcode_mrp/03-barcode-mo-main.png)

![Barcode Manufacturing Order by-products recording mode](../../docs/assets/stock_barcode_mrp/04-barcode-mo-byproducts.png)

![Barcode Manufacturing Order header edit form with target production quantity trigger](../../docs/assets/stock_barcode_mrp/05-barcode-mo-header-edit.png)

![Barcode Manufacturing Order component line edit form with digipad and stock availability card](../../docs/assets/stock_barcode_mrp/06-barcode-mo-line-edit.png)

![Barcode Manufacturing Order Actions and Print sheet](../../docs/assets/stock_barcode_mrp/07-barcode-mo-actions.png)

![Barcode Manufacturing Order main screen on mobile touch viewport](../../docs/assets/stock_barcode_mrp/22-barcode-mo-main.mobile.png)

Wave R1 refreshed S6 states:

![Barcode Manufacturing Orders kanban with pager 1-4 / 4, To Do and MO Ready filters](../../docs/assets/stock_barcode_mrp/22-barcode-mo-kanban.png)

![Barcode Manufacturing Orders kanban on mobile](../../docs/assets/stock_barcode_mrp/22-barcode-mo-kanban.mobile.png)

![Barcode Manufacturing Order WH/MO/00003 main screen with Producing card and component line](../../docs/assets/stock_barcode_mrp/23-barcode-mo-main.png)

![Barcode Manufacturing Order main screen on mobile](../../docs/assets/stock_barcode_mrp/23-barcode-mo-main.mobile.png)
