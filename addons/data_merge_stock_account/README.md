# WMS Accounting Merge (`data_merge_stock_account`)

Auto-installed bridge (`depends: data_cleaning, stock_account`) that adds an inventory
valuation warning/guard on product merges performed through Complete's Data Cleaning
deduplication engine.

## What it does

- Before merging duplicate `product.product` / `product.template` records, the bridge
  checks whether the merge can change inventory valuation:
  - products from **different product categories** (different valuation method /
    stock valuation account / cost method), or
  - products with **existing stock quants** / on-hand quantity.
- When affected, `data_merge.group.merge_records()` and `merge_multiple_records()` raise a
  `UserError` warning instead of silently merging; the UI surfaces it as a warning dialog.
  Resubmitting with `dm_stock_account_confirmed=True` in the context (the user confirmed)
  performs the merge. Automatic merges (`automatic_merge=True` context) are not blocked.
- Safe merges (same category, no stock) are not blocked.
- Overrides `product.product._merge_method` so the merge outcome dict matches what the
  engine expects (chatter log + post-merge archive/unlink), and re-runs
  `_correct_inventory_valuation` for affected products when stock_account is available.

## Interpretation and limits

- Public Data Cleaning docs name `data_merge_stock_account` (WMS Accounting Merge) as the
  module that "creates a warning in cases of products merging that may affect inventory
  valuation, if the Inventory app is installed". The exact Enterprise wording/UI is private,
  so the warning is implemented as an Odoo `UserError` confirmation guard with an explicit
  context override.
- Post-merge, `_correct_inventory_valuation(self.env.company._get_last_closing_date())` is
  invoked best-effort; heavy FIFO/AVCO replay is not re-tested beyond the dedicated tests.
- `i18n/tr.po` is NOT DONE in this time-box.

## License

`AGPL-3.0-only`
