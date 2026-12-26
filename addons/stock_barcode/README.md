Warehouse Barcode Scanner
=========================

AGPL-3.0-only Warehouse Barcode application for Odoo 20 Community. Supports HID keyboard
barcode scanners and touch controls for receipts, deliveries, internal transfers,
multi-barcode product matching, lot/serial/package/location scans, command barcodes
(``O-CMD.VALIDATE``, ``O-CMD.PACK``), inventory counts, and scan audit logging.

## Capabilities (Wave R1 barcode delta)

- **Serialised saves (R27):** line edits, line creation, deletion, put-in-pack, validation and
  inventory saves run one at a time through a single save queue, so quick scans cannot interleave
  and overwrite a newer line list with an older one. Action results are checked for a type before
  they are treated as an action, and a line split from a reserved source location keeps its
  reserved lot and location.
- **Receipt batch suggestion (R28/R29):** when a receipt uses reservations and the scanned product
  has no line with remaining demand (a new product, or a scan beyond the reserved remainder), a
  same-partner-side waiting receipt that expects the product opens the **Batch Receipts** dialog.
  Choosing **Batch Receipts** joins that receipt to a batch (creating one when needed), splits the
  other receipt's move line to keep its reservation for the remainder, sets the scanned quantity
  on the split line and opens the batch session with the line selected. Choosing **Add Product**
  adds a faulty selected extra line whose quantity increments on another scan; deleting it makes
  the next scan show the dialog again. A receipt of another contact is never offered.
- **Package data under tracking (R30):** loading a picking with package tracking also loads the
  source packages and result packages of its lines, their parent packages and the destination
  packages of destination packages (plus usable packages as before).
- **Barcode users count inventory (R31/R34):** users holding the Barcode privilege join the
  inventory-user groups used for count choices and assignment, and new count lines and due-quant
  lookups use the current date in the user's time zone (falling back to the browser's local zone).
- **Generate Lots dialog (R33):** compact dialog with side-by-side **Only One** / **All** mode
  radios, fixed-width label/input rows, lot/serial wording that follows the product tracking and
  mode, quantity received / number of serial numbers and quantity per lot fields, unit labels only
  when Units of Measure is enabled, and the product's next serial read with the
  `complete_next_serial` context flag.
- **Scrap source location (R35):** the barcode scrap form uses the transfer's destination location
  for a done transfer and its source location otherwise; a batch uses its first picking's source
  when not done and the selected line's picking destination (else the reference picking's
  destination) when done. A batch without pickings, and a draft batch, never offer Scrap.
- **Validation refresh (R36):** validating a draft transfer refreshes the barcode data before
  closing and only closes on done, so same-product moves merged during validation are not
  post-processed after deletion.
- **Put-in-pack guard (R38/R39):** with mandatory put-in-pack, scanning a product, source location
  or destination location while the selected line has a done quantity and no result package shows
  the package prompt; a selected line without a done quantity does not block scanning. Packing an
  empty or tracked-unlot line does not crash and returns to the barcode menu when the sheet closes.
- **Destination scan feedback (R37):** an accepted destination location scan plays the success
  sound and stops the scan routine.
- **Barcode list pager (R40/R45):** the fullscreen barcode list control panel keeps its standard
  pager (`1-3 / 3`, `1-12 / 12`) on desktop and mobile.
- **Batch cancel (R41):** the barcode cancel dialog cancels the batch when the operation runs on a
  batch and the single transfer otherwise, without requiring the Batch Transfers group; the
  Barcode User also receives access to `stock.picking.batch`.

## Screenshots

Captured on Complete's Odoo 20 Community / Barcode UI (`1600x900` desktop light/dark,
`390x844` mobile, single-warehouse demo database) under `docs/assets/stock_barcode/`.

Baseline captures:

![Barcode Home (Dark)](../../docs/assets/stock_barcode/01-barcode-home-dark.png)

![Barcode Home (Mobile)](../../docs/assets/stock_barcode/01-barcode-home.mobile.png)

![Barcode Home](../../docs/assets/stock_barcode/01-barcode-home.png)

![Operations](../../docs/assets/stock_barcode/02-operations.png)

![Picking Scanner (Mobile)](../../docs/assets/stock_barcode/03-picking-scanner.mobile.png)

![Picking Scanner](../../docs/assets/stock_barcode/03-picking-scanner.png)

![Inventory Count](../../docs/assets/stock_barcode/04-inventory-count.png)

Wave R1 refreshed states (S5):

![Barcode Scanner home](../../docs/assets/stock_barcode/16-barcode-home.png)

![Barcode Scanner home on mobile](../../docs/assets/stock_barcode/16-barcode-home.mobile.png)

![Barcode Operations with pager and Receipts, Delivery Orders and Manufacturing cards](../../docs/assets/stock_barcode/17-barcode-operations.png)

![Barcode Operations on mobile](../../docs/assets/stock_barcode/17-barcode-operations.mobile.png)

![Receipts list with pager 1-12 / 12 and To Do / Ready filters](../../docs/assets/stock_barcode/18-barcode-receipts-list.png)

![Receipts list on mobile](../../docs/assets/stock_barcode/18-barcode-receipts-list.mobile.png)

![Active receipt R1B/IN/0001 with two line cards and Add Product, Validate and Quality Checks footer](../../docs/assets/stock_barcode/19-barcode-receipt-initial.png)

![Active receipt on mobile](../../docs/assets/stock_barcode/19-barcode-receipt-initial.mobile.png)

![Active receipt in dark mode](../../docs/assets/stock_barcode/20-barcode-receipt-dark.png)

![Receipt actions sheet with Print and Operations sections](../../docs/assets/stock_barcode/21-barcode-actions-sheet.png)

![Receipt actions sheet on mobile](../../docs/assets/stock_barcode/21-barcode-actions-sheet.mobile.png)
