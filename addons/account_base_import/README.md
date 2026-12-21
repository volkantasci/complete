# Accounting Import (`account_base_import`)

Guided accounting setup and historical-ledger import workspace, bound to
Complete's shipped OCA Assets Management instead of an unshipped canonical
asset addon (Q2 Option A).

## Provides

- **Accounting Import Guide** client workspace reachable from Accounting
  Settings and Chart of Accounts.
- Code-based account upsert with multi-company code-mapping validation.
- Journal-item splitting into balanced draft moves with journal sequence
  overrides and an Import Summary drill-down wizard.
- Clean-room asset-import action wiring and XLSX template download
  endpoint against OCA `account_asset_management` models.

## Dependencies

`account_accountant`, `base_import`, `account_asset_management` (auto-install).

## Screenshots

- [Accounting Import Guide](../../docs/assets/account_base_import/account_import_guide.png)
- [Import Summary](../../docs/assets/account_base_import/account_import_summary.png)
- [Accounting Import Guide Mobile](../../docs/assets/account_base_import/account_import_guide_mobile.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
