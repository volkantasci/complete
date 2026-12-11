# MRP Barcode (`stock_barcode_mrp`)

Auto-installed bridge (`auto_install: True`) linking **Barcode** (`stock_barcode`) with **Manufacturing** (`mrp`).

- **Dependencies:** `stock_barcode`, `mrp`
- **License:** AGPL-3

## Capabilities

- Adds **Manufacturing** (`mrp_operation`) operation cards displaying ready MO counts (`count_mo_confirmed`) inside Barcode Operations, launching the fullscreen mobile Manufacturing Orders kanban (`mrp_action_kanban`) with **To Do** and **MO Ready** default filters and order/product barcode scan filtering (`filter_on_barcode`).
- Enables fullscreen Manufacturing Order execution (`stock_barcode_mo_client_action`) with the **Producing** finished-product header card (`HeaderComponent`), `+` lot/serial generation (`set_lot_producing`), joined header edit form launching the Change Production Quantity wizard (`change_production_qty` widget), proportional scaling (`barcode_update_qty_producing`), mandatory component/tracking scan bypasses and consumption-warning guards, dedicated **Register By-Product** mode with tracked by-product `+` lot generation, partial packing (`action_put_in_pack`), backorder completion, and phantom kit explosion grouped by BoM line.
- Dispatches Manufacturing Order and barcoded `mrp_operation` scanning from the Barcode main menu, handles atomic persistence at `/stock_barcode_mrp/save_barcode_data`, prints the RBAC-gated Manufacturing command & operation-type barcode PDF sheet (`barcode_mrp_commands_and_operation_types`, restricted to `mrp.group_mrp_user`, HTTP 404 otherwise), grants `stock_barcode.group_barcode_user` read access to `mrp.production`, `mrp.bom`, and `mrp.bom.line`, and restores the baseline Barcode Operations domain on uninstall (`restore_barcode_operation_types`).

## Screenshots

![Barcode Operations screen showing Manufacturing operation card and ready counter](../../docs/assets/stock_barcode_mrp/01-barcode-operations-mrp.png)

![Barcode Manufacturing Orders kanban with To Do and MO Ready filters](../../docs/assets/stock_barcode_mrp/02-barcode-mo-kanban.png)

![Barcode Manufacturing Order main screen with Producing card and completed component lines](../../docs/assets/stock_barcode_mrp/03-barcode-mo-main.png)

![Barcode Manufacturing Order by-products recording mode](../../docs/assets/stock_barcode_mrp/04-barcode-mo-byproducts.png)

![Barcode Manufacturing Order header edit form with target production quantity trigger](../../docs/assets/stock_barcode_mrp/05-barcode-mo-header-edit.png)

![Barcode Manufacturing Order component line edit form with digipad and stock availability card](../../docs/assets/stock_barcode_mrp/06-barcode-mo-line-edit.png)

![Barcode Manufacturing Order Actions and Print sheet](../../docs/assets/stock_barcode_mrp/07-barcode-mo-actions.png)

![Barcode Manufacturing Order main screen on mobile touch viewport](../../docs/assets/stock_barcode_mrp/22-barcode-mo-main.mobile.png)
