# UNSPSC Product Codes (`product_unspsc`)

United Nations Standard Products and Services Code classification catalog
for products and units of measure.

## Provides

- Searchable `product.unspsc.code` catalog with code/name display and
  active filtering for product and UoM categories.
- UNSPSC links on product templates and units of measure.
- Idempotent `post_init_hook` seed of clean-room public-standard codes and
  a clean `uninstall_hook` that removes only owned records (Q5).

## Dependencies

`account`.

## Screenshots

- [UNSPSC Codes](../../docs/assets/product_unspsc/unspsc_codes.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
