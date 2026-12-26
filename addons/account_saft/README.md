# SAF-T Base (`account_saft`)

Generic SAF-T audit-file export base built atop Complete's Accounting
Reports (`account_reports`) and its General Ledger custom handler.

## Provides

- General Ledger completeness warnings for company identity, phone and
  city/ZIP data.
- Structured account, partner, tax, journal and journal-entry extraction
  helpers plus clean-room SAF-T XML QWeb report templates ready for
  country-specific extensions.
- Tax table descriptions are omitted when a tax has no name and truncated to
  70 characters when a name exists, so the exported XML carries no empty
  description tags and no over-long labels.
- Automated tests for readiness warnings, extraction and XML rendering.

## Dependencies

`account_reports`.

## Screenshots

- [SAF-T General Ledger](../../docs/assets/account_saft/saft_general_ledger.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
and the batch-042 delta of slice
042-wave-r1-accounting-interfaces-compliance-platform from the locked slice
specifications.
