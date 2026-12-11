# Subcontract with Barcode (`stock_barcode_mrp_subcontracting`)

Auto-installed bridge (`auto_install: True`) linking **Barcode** (`stock_barcode`) with **MRP Subcontracting** (`mrp_subcontracting`).

- **Dependencies:** `stock_barcode`, `mrp_subcontracting`
- **License:** AGPL-3

## Capabilities

- Flags open subcontracted receipt lines (`is_subcontract_stock_barcode`) in Barcode payloads and adds the upper-right `account_tree` trigger (`show_subcontract_details`) opening the linked subcontracting Manufacturing Order directly from fullscreen Barcode with breadcrumb navigation back to the receipt.
- Enforces existing-lot selection mode (`hide_lot = False`, `hide_lot_name = True`) on tracked subcontracted lines, resolves or creates persisted `stock.lot` records on `lot_name` writes, and aligns newly created move lines to the parent subcontract move's source location.
- Preserves and resynchronizes linked subcontracting Manufacturing Orders across partial receipt splits (`split_uncompleted_moves`, `_clean_merged`, and `_subcontracted_produce`) without cancelling or discarding lot-assigned orders.

## Screenshots

![Barcode subcontracted incoming receipt with subcontract details action button (desktop light)](../../docs/assets/stock_barcode_mrp_subcontracting/08-barcode-subcontract-receipt.png)

![Subcontracting Manufacturing Order component recording form opened from Barcode](../../docs/assets/stock_barcode_mrp_subcontracting/09-barcode-subcontract-details.png)

![Barcode subcontracted incoming receipt in dark mode](../../docs/assets/stock_barcode_mrp_subcontracting/21-barcode-subcontract-receipt.dark.png)
