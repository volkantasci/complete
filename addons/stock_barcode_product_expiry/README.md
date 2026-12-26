# Barcode Expiry (`stock_barcode_product_expiry`)

Auto-installed bridge (`auto_install: True`) linking **Barcode** (`stock_barcode`) with **Product Expiration Date** (`product_expiry`).

- **Dependencies:** `stock_barcode`, `product_expiry`
- **License:** AGPL-3

## Capabilities

- Serializes product expiration flags, shelf-life offsets (`use_expiration_date`, `use_time`, `expiration_time`), line/lot `expiration_date`, and expired state (`is_expired`) across Barcode transfer, manufacturing, quant, and lazy barcode lookup payloads.
- Renders muted italic formatted expiration dates inline beside tracked lot names on Barcode line cards in light mode, dark mode, and mobile viewports.
- Adds the **Expiration Date** section directly beneath **Serial/Lot Number** on the line edit form—read-only with formatted datetime for persisted lots and editable (`datetime-local`) when entering new lots—paired with a clearly separated warning icon and non-clipped **This lot is expired** message.
- Decodes GS1 AI `17` (expiration date) and AI `15` (best-before date, offset by `use_time` days when AI `17` is absent) normalized to local noon, persisting expiration updates onto move lines and newly created `stock.lot` records.
- **Expiry confirmation dialog access (R32):** users holding the Barcode privilege receive create/read access to `expiry.picking.confirmation` through a module security rule, so a barcode-only user can open the expiry confirmation dialog when confirming expired lots during a barcode receipt; the dialog fields, messages and buttons are unchanged.
- The expiry surfaces have no new visual state in Wave R1; the baseline captures below stay the reference.

## Screenshots

![Barcode perishable receipt showing inline muted italic expiration date (desktop light)](../../docs/assets/stock_barcode_product_expiry/10-barcode-expiry-receipt.png)

![Barcode line edit form with Expiration Date and non-clipped expired lot warning (desktop light)](../../docs/assets/stock_barcode_product_expiry/11-barcode-expiry-line-edit.png)

![Barcode perishable receipt with inline expiration dates in dark mode](../../docs/assets/stock_barcode_product_expiry/20-barcode-expiry-receipt.dark.png)

![Barcode line edit form with Expiration Date and expired lot warning on mobile touch viewport](../../docs/assets/stock_barcode_product_expiry/24-barcode-expiry-line-edit.mobile.png)
