# SAF-T Import (`account_saft_import`)

Accounting history importer for standard SAF-T XML files, integrated with
the guided Accounting Import workspace.

## Provides

- SAF-T Import wizard parsing accounts, partners, taxes, journals and
  historical journal items from standard SAF-T XML namespaces.
- Optional opening-balance adjustment entry and Import Summary review.
- Import-guide integration and tests for master data, moves, opening
  balances and malformed files.

## Dependencies

`account_saft`, `account_base_import`.

## Screenshots

- [SAF-T Import Wizard](../../docs/assets/account_saft_import/saft_import_wizard.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
