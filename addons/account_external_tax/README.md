# External Tax (`account_external_tax`)

Generic abstract interface for external tax calculation engines, with no
live vendor connector required.

## Provides

- Reusable external-tax mixin and computed `is_tax_computed_externally`
  flag.
- **Compute Taxes** action on eligible draft invoices, zero-amount tax
  repartition retention and refresh hooks on posting, customer portal
  detail and payment-link generation.
- Tests for interface behavior, zero-line retention and portal refresh.

## Dependencies

`account`, `payment`.

## Screenshots

- [External Tax Invoice Form](../../docs/assets/account_external_tax/external_tax_invoice.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
